import asyncio
import hmac
import random
import secrets

from termhub import __version__, adminfile
from termhub.config import (
    AUTH_FAIL_DELAY, DISC_PORT, HANDSHAKE_TIMEOUT, IDLE_TIMEOUT, MAX_AUTH_FAILURES,
    MAX_LINE, MAX_PER_IP, MAX_WRITE_BUFFER, NAME_MAX, PREAUTH_MARGIN, SHUTDOWN_GRACE,
)
from termhub.netutil import ip_allowed
from termhub.protocol import check_proof, decode, encode, err
from termhub.sanitize import clean, valid_nick
from termhub.server.discovery import DiscoveryResponder
from termhub.server.handlers import dispatch
from termhub.server.session import Session


class Server:
    def __init__(self, name, max_clients, password, bind, port, allow_public):
        self.name = clean(name, NAME_MAX) or "termhub"
        self.max = max_clients
        self.password = password or ""
        self.bind = bind
        self.port = port
        self.allow_public = allow_public
        self.users = {}
        self.conns = set()
        self.per_ip = {}
        self.banned = set()
        self.fails = {}
        self.token = secrets.token_hex(16)
        self.discovery_id = secrets.token_hex(8)
        self.stop_ev = None
        self.loop = None

    def ip_ok(self, ip):
        return ip_allowed(ip, self.allow_public)

    def info(self):
        return {"id": self.discovery_id, "name": self.name, "port": self.port,
                "auth": bool(self.password), "users": len(self.users), "max": self.max}

    def stopping(self):
        return self.stop_ev is not None and self.stop_ev.is_set()

    def request_stop(self):
        self.loop.call_soon_threadsafe(self.stop_ev.set)

    def send(self, session, obj):
        try:
            if session.writer.transport.get_write_buffer_size() > MAX_WRITE_BUFFER:
                session.writer.close()
                return
            session.writer.write(encode(obj))
        except Exception:
            pass

    def broadcast(self, obj, skip=None):
        for user in list(self.users.values()):
            if user is not skip:
                self.send(user, obj)

    def sysmsg(self, text, skip=None):
        self.broadcast({"t": "sys", "m": text}, skip)

    def free_nick(self):
        while True:
            nick = "user_%04d" % random.randint(0, 9999)
            if nick not in self.users:
                return nick

    async def read(self, session, timeout):
        try:
            line = await asyncio.wait_for(session.reader.readline(), timeout)
        except Exception:
            return None
        return decode(line) if line else None

    def _admit(self, session):
        ip = session.ip
        if not self.ip_ok(ip):
            return False
        if ip in self.banned:
            self.send(session, err("Vous etes banni de ce salon."))
            return False
        if len(self.conns) >= self.max + PREAUTH_MARGIN:
            self.send(session, err("Serveur occupe."))
            return False
        if not session.is_loopback and self.per_ip.get(ip, 0) >= MAX_PER_IP:
            self.send(session, err("Trop de connexions depuis votre machine."))
            return False
        self.conns.add(session)
        self.per_ip[ip] = self.per_ip.get(ip, 0) + 1
        return True

    def _release(self, session):
        self.conns.discard(session)
        self.per_ip[session.ip] = max(0, self.per_ip.get(session.ip, 1) - 1)

    async def _greet(self, session):
        session.nonce = secrets.token_hex(16)
        self.send(session, {"t": "hello", "server": self.name, "v": __version__,
                            "auth": bool(self.password), "nonce": session.nonce})
        join = await self.read(session, HANDSHAKE_TIMEOUT)
        if not join or join.get("t") != "join":
            return None
        return join

    def _is_local_admin(self, session, join):
        candidate = join.get("admin")
        return bool(session.is_loopback and isinstance(candidate, str)
                    and hmac.compare_digest(candidate.encode(), self.token.encode()))

    async def _authenticate(self, session, join):
        if check_proof(self.password, session.nonce, join.get("proof")):
            return True
        failures = self.fails[session.ip] = self.fails.get(session.ip, 0) + 1
        if failures >= MAX_AUTH_FAILURES:
            self.banned.add(session.ip)
        await asyncio.sleep(AUTH_FAIL_DELAY)
        self.send(session, err("Mot de passe incorrect."))
        return False

    def _register(self, session, join, is_admin):
        wanted = join.get("nick")
        notice = None
        if valid_nick(wanted) and wanted.lower() not in self.users:
            nick = wanted
        else:
            nick = self.free_nick()
            if wanted:
                notice = "Pseudo invalide ou deja pris, vous etes %s." % nick
        session.nick = nick
        session.admin = is_admin
        self.users[nick.lower()] = session
        self.send(session, {"t": "welcome", "nick": nick, "server": self.name,
                            "admin": is_admin, "notice": notice,
                            "users": [u.nick for u in self.users.values()]})
        self.sysmsg("%s a rejoint le salon" % nick, skip=session)

    async def _serve(self, session):
        while True:
            message = await self.read(session, IDLE_TIMEOUT)
            if message is None or not dispatch(self, session, message):
                break

    def _cleanup(self, session, counted):
        if session.nick and self.users.get(session.nick.lower()) is session:
            del self.users[session.nick.lower()]
            self.sysmsg("%s s'est deconnecte" % session.nick)
        if counted:
            self._release(session)
        try:
            session.writer.close()
        except Exception:
            pass

    async def handle(self, reader, writer):
        peer = writer.get_extra_info("peername") or ("?", 0)
        session = Session(reader, writer, peer[0])
        counted = False
        try:
            counted = self._admit(session)
            if not counted:
                return
            join = await self._greet(session)
            if join is None:
                return
            is_admin = self._is_local_admin(session, join)
            if join.get("ctl") == "stop" and is_admin:
                self.send(session, {"t": "sys", "m": "arret demande"})
                self.stop_ev.set()
                return
            if self.password and not is_admin and not await self._authenticate(session, join):
                return
            # WARNING: aucun await entre ce test et _register, sinon la limite --max peut etre depassee.
            if len(self.users) >= self.max:
                self.send(session, err("Salon plein."))
                return
            self._register(session, join, is_admin)
            await self._serve(session)
        except Exception:
            pass
        finally:
            self._cleanup(session, counted)

    async def _start_discovery(self):
        loop = asyncio.get_running_loop()
        try:
            transport, _ = await loop.create_datagram_endpoint(
                lambda: DiscoveryResponder(self),
                local_addr=(self.bind, DISC_PORT), allow_broadcast=True)
            return transport
        except Exception as e:
            print("(decouverte automatique indisponible : %s)" % e)
            return None

    async def run(self, ready=None):
        self.loop = asyncio.get_running_loop()
        self.stop_ev = asyncio.Event()
        # TODO: chiffrement TLS, les messages circulent en clair
        listener = await asyncio.start_server(self.handle, self.bind, self.port, limit=MAX_LINE)
        discovery = await self._start_discovery()
        adminfile.write(self.token, self.port)
        if ready:
            ready.set()
        await self.stop_ev.wait()
        await asyncio.sleep(SHUTDOWN_GRACE)
        listener.close()
        for session in list(self.conns):
            try:
                session.writer.close()
            except Exception:
                pass
        if discovery:
            discovery.close()
        adminfile.remove()
