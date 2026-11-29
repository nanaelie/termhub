#!/usr/bin/env python3

"""
termhub - chat texte en reseau local, dans le terminal.
Python 3.8+, bibliotheque standard uniquement.
"""

import argparse
import asyncio
import getpass
import hashlib
import hmac
import ipaddress
import json
import inspect
import os
import random
import re
import secrets
import shutil
import socket
import sys
import threading
import time
import unicodedata
import _thread
from pathlib import Path

try:
    import readline
    READLINE_AVAILABLE = True
except ImportError:
    READLINE_AVAILABLE = False

VERSION = "0.1.1"
TCP_PORT = 5598
DISC_PORT = 5599
MAGIC = b"TERMHUB_DISCOVER_V1"

MAX_LINE = 2048
MAX_MSG = 500
MAX_PER_IP = 3
DEFAULT_MAX = 30
RATE_BURST = 5
RATE_PER_SEC = 1.0
IDLE_TIMEOUT = 300
HANDSHAKE_TIMEOUT = 10
NICK_RE = re.compile(r"^[A-Za-z0-9_-]{2,16}$")
RESERVED = {"server", "serveur", "system", "admin", "root", "ctl", "termhub"}
ADMIN_FILE = Path.home() / ".termhub_admin"

def clean(s, limit):
    """Supprime TOUS les caracteres de controle/format (ESC, \\n, bidi...) :
    empeche l'injection de sequences ANSI ou le faux affichage dans le terminal."""
    if not isinstance(s, str):
        return ""
    s = "".join(ch for ch in s if unicodedata.category(ch)[0] != "C")
    return s.strip()[:limit]

def local_ip():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()

def proof_for(password, nonce):
    return hmac.new(password.encode(), nonce.encode(), hashlib.sha256).hexdigest()

def err(msg):
    return {"t": "err", "m": msg}
class Conn:
    __slots__ = ("r", "w", "ip", "nick", "admin", "tokens", "last", "strikes")

    def __init__(self, r, w, ip):
        self.r, self.w, self.ip = r, w, ip
        self.nick = None
        self.admin = False
        self.tokens = float(RATE_BURST)
        self.last = time.monotonic()
        self.strikes = 0

class Discovery(asyncio.DatagramProtocol):
    def __init__(self, srv):
        self.srv = srv
        self.t = None

    def connection_made(self, transport):
        self.t = transport

    def datagram_received(self, data, addr):
        if data != MAGIC or not self.srv.ip_ok(addr[0]):
            return
        info = {"name": self.srv.name, "port": self.srv.port,
                "auth": bool(self.srv.password),
                "users": len(self.srv.users), "max": self.srv.max}
        try:
            self.t.sendto(json.dumps(info).encode(), addr)
        except Exception:
            pass

class Server:
    def __init__(self, name, max_clients, password, bind, port, allow_public):
        self.name = clean(name, 32) or "termhub"
        self.max = max_clients
        self.password = password or ""
        self.bind, self.port, self.allow_public = bind, port, allow_public
        self.users = {}
        self.conns = set()
        self.per_ip = {}
        self.banned = set()
        self.fails = {}
        self.token = secrets.token_hex(16)
        self.stop_ev = None
        self.loop = None

    def ip_ok(self, ip):
        if self.allow_public:
            return True
        try:
            a = ipaddress.ip_address(ip.split("%")[0])
        except ValueError:
            return False
        return a.is_private or a.is_loopback or a.is_link_local

    def send(self, c, obj):
        try:
            if c.w.transport.get_write_buffer_size() > 65536:
                c.w.close()
                return
            c.w.write((json.dumps(obj, ensure_ascii=False) + "\n").encode("utf-8"))
        except Exception:
            pass

    def broadcast(self, obj, skip=None):
        for u in list(self.users.values()):
            if u is not skip:
                self.send(u, obj)

    def sysmsg(self, text, skip=None):
        self.broadcast({"t": "sys", "m": text}, skip)

    def allow(self, c):
        now = time.monotonic()
        c.tokens = min(RATE_BURST, c.tokens + (now - c.last) * RATE_PER_SEC)
        c.last = now
        if c.tokens >= 1:
            c.tokens -= 1
            return True
        c.strikes += 1
        return False

    def free_nick(self):
        while True:
            n = "user_%04d" % random.randint(0, 9999)
            if n not in self.users:
                return n

    async def read(self, c, timeout):
        try:
            line = await asyncio.wait_for(c.r.readline(), timeout)
            if not line:
                return None
            m = json.loads(line.decode("utf-8"))
            return m if isinstance(m, dict) else None
        except Exception:
            return None

    async def handle(self, reader, writer):
        peer = writer.get_extra_info("peername") or ("?", 0)
        ip = peer[0]
        c = Conn(reader, writer, ip)
        loop_ip = ip in ("127.0.0.1", "::1")
        counted = False
        try:
            if not self.ip_ok(ip):
                return
            if ip in self.banned:
                self.send(c, err("Vous etes banni de ce salon."))
                return
            if len(self.conns) >= self.max + 10:
                self.send(c, err("Serveur occupe."))
                return
            if not loop_ip and self.per_ip.get(ip, 0) >= MAX_PER_IP:
                self.send(c, err("Trop de connexions depuis votre machine."))
                return
            self.conns.add(c)
            self.per_ip[ip] = self.per_ip.get(ip, 0) + 1
            counted = True

            nonce = secrets.token_hex(16)
            self.send(c, {"t": "hello", "server": self.name, "v": VERSION,
                          "auth": bool(self.password), "nonce": nonce})
            join = await self.read(c, HANDSHAKE_TIMEOUT)
            if not join or join.get("t") != "join":
                return

            adm = join.get("admin")
            admin = bool(loop_ip and isinstance(adm, str) and
                         hmac.compare_digest(adm.encode(), self.token.encode()))
            if join.get("ctl") == "stop" and admin:
                self.send(c, {"t": "sys", "m": "arret demande"})
                self.stop_ev.set()
                return

            if self.password and not admin:
                p = join.get("proof")
                good = proof_for(self.password, nonce)
                if not isinstance(p, str) or not hmac.compare_digest(p.encode(), good.encode()):
                    n = self.fails[ip] = self.fails.get(ip, 0) + 1
                    if n >= 5:
                        self.banned.add(ip)
                    await asyncio.sleep(1)
                    self.send(c, err("Mot de passe incorrect."))
                    return

            if len(self.users) >= self.max:
                self.send(c, err("Salon plein."))
                return

            want, notice = join.get("nick"), None
            if (isinstance(want, str) and NICK_RE.match(want)
                    and want.lower() not in RESERVED and want.lower() not in self.users):
                nick = want
            else:
                nick = self.free_nick()
                if want:
                    notice = "Pseudo invalide ou deja pris, vous etes %s." % nick
            c.nick, c.admin = nick, admin
            self.users[nick.lower()] = c
            self.send(c, {"t": "welcome", "nick": nick, "server": self.name, "admin": admin,
                          "users": [u.nick for u in self.users.values()], "notice": notice})
            self.sysmsg("%s a rejoint le salon" % nick, skip=c)

            while True:
                m = await self.read(c, IDLE_TIMEOUT)
                if m is None or not self.dispatch(c, m):
                    break
        except Exception:
            pass
        finally:
            if c.nick and self.users.get(c.nick.lower()) is c:
                del self.users[c.nick.lower()]
                self.sysmsg("%s s'est deconnecte" % c.nick)
            if counted:
                self.conns.discard(c)
                self.per_ip[ip] = max(0, self.per_ip.get(ip, 1) - 1)
            try:
                writer.close()
            except Exception:
                pass

    def dispatch(self, c, m):
        t = m.get("t")
        if t == "ping":
            return True
        if t == "quit":
            return False
        if not self.allow(c):
            if c.strikes >= 10:
                self.send(c, err("Flood : vous etes deconnecte."))
                return False
            self.send(c, err("Doucement ! (limite de debit)"))
            return True

        text = clean(m.get("text"), MAX_MSG)
        if t == "msg":
            if text:
                self.broadcast({"t": "msg", "from": c.nick, "text": text}, skip=c)
        elif t == "me":
            if text:
                self.broadcast({"t": "me", "from": c.nick, "text": text}, skip=c)
        elif t == "dm":
            to = self.users.get(str(m.get("to", "")).lower())
            if not text:
                pass
            elif not to or to is c:
                self.send(c, err("Destinataire introuvable."))
            else:
                self.send(to, {"t": "dm", "from": c.nick, "text": text})
                self.send(c, {"t": "sys", "m": "(prive -> %s) %s" % (to.nick, text)})
        elif t == "nick":
            new = m.get("nick")
            if not isinstance(new, str) or not NICK_RE.match(new) or new.lower() in RESERVED:
                self.send(c, err("Pseudo invalide (2-16 car. : lettres, chiffres, _ -)."))
            elif new.lower() in self.users and self.users[new.lower()] is not c:
                self.send(c, err("Pseudo deja pris."))
            else:
                old = c.nick
                del self.users[old.lower()]
                c.nick = new
                self.users[new.lower()] = c
                self.sysmsg("%s s'appelle maintenant %s" % (old, new))
        elif t == "list":
            names = ["%s (%s)" % (u.nick, u.ip) if c.admin else u.nick
                     for u in self.users.values()]
            self.send(c, {"t": "users", "users": names})
        elif t in ("kick", "ban", "say", "stop"):
            if not c.admin:
                self.send(c, err("Reserve a l'hote du salon."))
                return True
            if t == "say":
                if text:
                    self.sysmsg("[ANNONCE] " + text)
            elif t == "stop":
                self.sysmsg("Le serveur va s'arreter.")
                self.stop_ev.set()
            else:
                target = self.users.get(str(m.get("to", "")).lower())
                if not target:
                    self.send(c, err("Utilisateur introuvable."))
                elif target.admin:
                    self.send(c, err("Impossible sur l'hote."))
                else:
                    if t == "ban":
                        self.banned.add(target.ip)
                    self.send(target, err("Vous avez ete %s." % ("banni" if t == "ban" else "expulse")))
                    self.sysmsg("%s a ete %s" % (target.nick, "banni" if t == "ban" else "expulse"))
                    target.w.close()
        else:
            self.send(c, err("Commande inconnue."))
        return True

    async def run(self, ready=None):
        self.loop = asyncio.get_running_loop()
        self.stop_ev = asyncio.Event()
        server = await asyncio.start_server(self.handle, self.bind, self.port, limit=MAX_LINE)
        transport = None
        try:
            transport, _ = await self.loop.create_datagram_endpoint(
                lambda: Discovery(self), local_addr=(self.bind, DISC_PORT), allow_broadcast=True)
        except Exception as e:

            print("(decouverte automatique indisponible : %s)" % e)
        try:
            fd = os.open(str(ADMIN_FILE), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            os.write(fd, json.dumps({"token": self.token, "port": self.port}).encode())
            os.close(fd)
        except OSError:
            pass
        if ready:
            ready.set()
        await self.stop_ev.wait()
        await asyncio.sleep(0.4)
        server.close()
        for c in list(self.conns):
            try:
                c.w.close()
            except Exception:
                pass
        if transport:
            transport.close()
        try:
            ADMIN_FILE.unlink()
        except OSError:
            pass
def discover(wait=1.5):
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
    s.settimeout(0.25)
    targets = {"255.255.255.255", "127.0.0.1"}
    ip = local_ip()
    if ip != "127.0.0.1":
        targets.add(".".join(ip.split(".")[:3] + ["255"]))
    for t in targets:
        try:
            s.sendto(MAGIC, (t, DISC_PORT))
        except OSError:
            pass
    found, end = {}, time.time() + wait
    while time.time() < end:
        try:
            data, addr = s.recvfrom(2048)
        except socket.timeout:
            continue
        except OSError:
            break
        try:
            info = json.loads(data.decode("utf-8"))
            port = int(info["port"])
            if not 1 <= port <= 65535:
                continue
            found[(addr[0], port)] = {"name": clean(info.get("name"), 32) or "?",
                                      "auth": bool(info.get("auth")),
                                      "users": int(info.get("users", 0)),
                                      "max": int(info.get("max", 0))}
        except Exception:
            continue
    s.close()
    return found
class Chat:
    def __init__(self, host, port, nick="", password=None, admin=None, ctl=None):
        self.host, self.port, self.nick = host, port, nick or ""
        self.password, self.admin, self.ctl = password, admin, ctl
        self.alive = False
        self.is_admin = False
        self.slock = threading.Lock()
        self.plock = threading.Lock()

    def recv(self):
        line = self.rf.readline(16384)
        if not line or not line.endswith(b"\n"):
            return None
        try:
            m = json.loads(line.decode("utf-8"))
            return m if isinstance(m, dict) else None
        except ValueError:
            return None

    def send(self, obj):
        data = (json.dumps(obj, ensure_ascii=False) + "\n").encode("utf-8")
        with self.slock:
            self.sock.sendall(data)

    def connect(self):
        self.sock = socket.create_connection((self.host, self.port), timeout=5)
        self.sock.settimeout(None)
        self.rf = self.sock.makefile("rb")
        hello = self.recv()
        if not hello:
            raise ConnectionError("pas de reponse du serveur")
        if hello.get("t") == "err":
            raise ConnectionError(clean(hello.get("m"), 200))
        if hello.get("t") != "hello":
            raise ConnectionError("serveur incompatible")
        self.server_name = clean(hello.get("server"), 32)
        join = {"t": "join", "nick": self.nick}
        if self.admin:
            join["admin"] = self.admin
        if self.ctl:
            join["ctl"] = self.ctl
        elif hello.get("auth") and not self.admin:
            if self.password is None:
                self.password = getpass.getpass("Mot de passe du salon : ")
            join["proof"] = proof_for(self.password, str(hello.get("nonce", "")))
        self.send(join)
        if self.ctl:
            self.recv()
            self.sock.close()
            return
        w = self.recv()
        if not w:
            raise ConnectionError("connexion fermee par le serveur")
        if w.get("t") == "err":
            raise ConnectionError(clean(w.get("m"), 200))
        self.nick = clean(w.get("nick"), 16)
        self.is_admin = bool(w.get("admin"))
        self.alive = True
        if w.get("notice"):
            print("!! " + clean(w["notice"], 200))
        users = [clean(u, 16) for u in w.get("users", []) if isinstance(u, str)]
        print("Connecte a '%s' en tant que [%s]."
              % (self.server_name, self.nick))
        print("Utilisateurs : %s"
                    % (", ".join(users)))

    def timestamp(self):
        return time.strftime("%H:%M").lstrip("0")

    def prompt(self):
        return "[%s:%s]>> " % (self.nick, self.timestamp())

    def show(self, text, label=None):
        with self.plock:
            prefix = label or text[0]
            line = "[%s:%s]>> %s" % (prefix, self.timestamp(), text[1] if label else text[1])
            if READLINE_AVAILABLE:
                current = readline.get_line_buffer()
                sys.stdout.write("\r" + line + "\n" + self.prompt() + current)
                readline.redisplay()
            else:
                cols = shutil.get_terminal_size((80, 20)).columns - 1
                sys.stdout.write("\r" + line + " " * max(0, cols - len(line)) + "\n" + self.prompt())
            sys.stdout.flush()

    def show_message(self, sender, message):
        with self.plock:
            line = "[%s:%s]>> %s" % (sender, self.timestamp(), message)
            if READLINE_AVAILABLE:
                current = readline.get_line_buffer()
                sys.stdout.write("\r" + line + "\n" + self.prompt() + current)
                readline.redisplay()
            else:
                cols = shutil.get_terminal_size((80, 20)).columns - 1
                sys.stdout.write("\r" + line + " " * max(0, cols - len(line)) + "\n" + self.prompt())
            sys.stdout.flush()

    def reader(self):
        while self.alive:
            m = self.recv()
            if m is None:
                break
            t = m.get("t")
            if t == "msg":
                self.show_message(clean(m.get("from"), 16), clean(m.get("text"), MAX_MSG))
            elif t == "me":
                self.show_message(clean(m.get("from"), 16), "* " + clean(m.get("text"), MAX_MSG))
            elif t == "dm":
                self.show_message(clean(m.get("from"), 16) + "/info", "[prive] " + clean(m.get("text"), MAX_MSG))
            elif t == "sys":
                self.show_message("info", clean(m.get("m"), 300))
            elif t == "err":
                self.show_message("warning", clean(m.get("m"), 300))
            elif t == "users":
                us = [clean(u, 40) for u in m.get("users", []) if isinstance(u, str)]
                self.show_message("info", "Connectes (%d) : %s" % (len(us), ", ".join(us)))
        if self.alive:
            self.alive = False
            print("\nConnexion perdue. (appuyez sur Entree si le terminal ne se ferme pas)")
            _thread.interrupt_main()

    def pinger(self):
        while self.alive:
            time.sleep(60)
            try:
                self.send({"t": "ping"})
            except OSError:
                return

    def help(self):
        print("Commandes :\n"
              "  /help            cette aide\n"
              "  /list            qui est connecte\n"
              "  /nick <nom>      changer de pseudo\n"
              "  /w <nom> <msg>   message prive\n"
              "  /me <action>     action ('* nom action')\n"
              "  /q               quitter")
        if self.is_admin:
            print("Hote :\n  /kick <nom>   /ban <nom>   /say <annonce>   /stop")

    def command(self, line):
        cmd, _, rest = line[1:].partition(" ")
        cmd, rest = cmd.lower(), rest.strip()
        if cmd in ("q", "quit", "exit"):
            return False
        if cmd in ("help", "h", "?"):
            self.help()
        elif cmd in ("list", "who", "users"):
            self.send({"t": "list"})
        elif cmd == "nick":
            self.send({"t": "nick", "nick": rest})
        elif cmd == "me":
            self.send({"t": "me", "text": rest})
        elif cmd in ("w", "msg", "dm"):
            to, _, text = rest.partition(" ")
            self.send({"t": "dm", "to": to, "text": text})
        elif cmd in ("kick", "ban"):
            self.send({"t": cmd, "to": rest})
        elif cmd == "say":
            self.send({"t": "say", "text": rest})
        elif cmd == "stop":
            self.send({"t": "stop"})
        else:
            print("!! Commande inconnue. Tapez /help")
        return True

    def run(self):
        if not READLINE_AVAILABLE:
            print("Attention : readline est indisponible. L'edition de la ligne de commande peut etre limitee : retour arriere et deplacements du curseur peuvent ne pas fonctionner correctement.", file=sys.stderr)
        threading.Thread(target=self.reader, daemon=True).start()
        threading.Thread(target=self.pinger, daemon=True).start()
        print("Tapez /help pour les commandes, /q pour quitter.")
        try:
            while self.alive:
                try:
                    line = input(self.prompt())
                except EOFError:
                    break
                line = line.strip()
                if not line:
                    continue
                if line.startswith("/"):
                    if not self.command(line):
                        break
                else:
                    self.send({"t": "msg", "text": line})
                    self.show_message(self.nick, "<< " + line)
        except (KeyboardInterrupt, OSError):
            pass
        finally:
            was = self.alive
            self.alive = False
            try:
                if was:
                    self.send({"t": "quit"})
                self.sock.close()
            except OSError:
                pass
            print("Deconnecte.")
def start_host(max_clients=DEFAULT_MAX, name=None, ask_password=False, port=TCP_PORT,
               bind="0.0.0.0", allow_public=False, nick="", headless=False):
    password = os.environ.get("TERMHUB_PASSWORD") or None
    if ask_password:
        password = getpass.getpass("Mot de passe du salon (vide = aucun) : ") or None
    srv = Server(name or (socket.gethostname() + "-hub"), max_clients, password,
                 bind, port, allow_public)
    ready, errs = threading.Event(), []

    def runner():
        try:
            asyncio.run(srv.run(ready))
        except Exception as e:
            errs.append(e)
            ready.set()

    t = threading.Thread(target=runner, daemon=True)
    t.start()
    ready.wait(10)
    if errs:
        raise errs[0]
    ip = local_ip()
    print("Salon '%s' demarre (max %d) sur %s:%d%s" % (
        srv.name, max_clients, ip, port, " [protege par mot de passe]" if password else ""))
    if headless:
        print("Mode serveur seul. Ctrl+C ou 'python termhub.py stop' pour arreter.")
        try:
            t.join()
        except KeyboardInterrupt:
            srv.loop.call_soon_threadsafe(srv.stop_ev.set)
            t.join(3)
        return 0
    chat = Chat("127.0.0.1", port, nick, admin=srv.token)
    chat.connect()
    chat.run()
    if not srv.stop_ev.is_set():
        srv.loop.call_soon_threadsafe(srv.stop_ev.set)
    t.join(3)
    return 0

def cmd_start(a):
    try:
        return start_host(a.max, a.name, a.password, a.port, a.bind,
                          a.allow_public, a.nick, a.headless)
    except OSError as e:
        print("Impossible de demarrer le serveur (%s). Un salon tourne peut-etre deja ici." % e)
        return 1

def cmd_scan(a):
    found = discover()
    if not found:
        print("Aucun salon trouve.")
        return 1
    for (ip, port), i in found.items():
        print("%s:%d  '%s'  %d/%d%s" % (ip, port, i["name"], i["users"], i["max"],
                                        "  [mot de passe]" if i["auth"] else ""))
    return 0

def cmd_stop(a):
    try:
        info = json.loads(ADMIN_FILE.read_text())
        Chat("127.0.0.1", int(info["port"]), admin=info["token"], ctl="stop").connect()
        print("Serveur arrete.")
        return 0
    except Exception:
        print("Aucun serveur termhub local a arreter.")
        return 1

def cmd_join(a):
    host, port = a.host, a.port
    if not host:
        found = discover()
        if not found:
            if a.no_host:
                print("Aucun salon trouve.")
                return 1
            print("Aucun salon trouve : demarrage d'un nouveau salon...")
            try:
                return start_host(nick=a.nick)
            except OSError:
                found = discover()
                if not found:
                    print("Impossible de demarrer ou rejoindre un salon.")
                    return 1
        keys = list(found)
        if len(keys) == 1:
            host, port = keys[0]
        else:
            for n, (ip, p) in enumerate(keys, 1):
                i = found[(ip, p)]
                print("%d) %s  (%s:%d)  %d/%d" % (n, i["name"], ip, p, i["users"], i["max"]))
            try:
                host, port = keys[int(input("Numero du salon : ")) - 1]
            except (ValueError, IndexError, EOFError):
                print("Choix invalide.")
                return 1
    try:
        chat = Chat(host, port, a.nick)
        chat.connect()
    except (OSError, ConnectionError) as e:
        print("Connexion impossible : %s" % e)
        return 1
    chat.run()
    return 0

class NoColorArgumentParser(argparse.ArgumentParser):
    def __init__(self, *args, **kwargs):
        if "color" in inspect.signature(argparse.ArgumentParser).parameters:
            kwargs["color"] = False
        super().__init__(*args, **kwargs)

def main():
    ap = NoColorArgumentParser(prog="termhub", description="Chat LAN dans le terminal.")
    ap.add_argument("-v", "--version", action="version", version="%(prog)s " + VERSION)
    sub = ap.add_subparsers(dest="cmd")

    j = sub.add_parser("join", help="rejoindre un salon (defaut)")
    j.add_argument("--host", help="IP du serveur (sinon decouverte auto)")
    j.add_argument("--port", type=int, default=TCP_PORT)
    j.add_argument("--nick", default="")
    j.add_argument("--no-host", action="store_true", help="ne pas demarrer de salon si aucun trouve")
    j.set_defaults(fn=cmd_join)

    s = sub.add_parser("start", help="demarrer un salon")
    s.add_argument("--max", type=int, default=DEFAULT_MAX, help="connexions max (1-500)")
    s.add_argument("--name", help="nom du salon")
    s.add_argument("--password", action="store_true", help="demande un mot de passe (ou TERMHUB_PASSWORD)")
    s.add_argument("--port", type=int, default=TCP_PORT)
    s.add_argument("--bind", default="0.0.0.0")
    s.add_argument("--allow-public", action="store_true",
                   help="accepter aussi les IP publiques (deconseille)")
    s.add_argument("--headless", action="store_true", help="serveur seul, sans chat")
    s.add_argument("--nick", default="")
    s.set_defaults(fn=cmd_start)

    sub.add_parser("stop", help="arreter le serveur local").set_defaults(fn=cmd_stop)
    sub.add_parser("scan", help="lister les salons du reseau").set_defaults(fn=cmd_scan)

    argv = sys.argv[1:]
    if not argv or argv[0] not in ("join", "start", "stop", "scan", "-h", "--help", "-v", "--version"):
        argv = ["join"] + argv

    a = ap.parse_args(argv)
    if a.cmd == "start" and not 1 <= a.max <= 500:
        ap.error("--max doit etre entre 1 et 500")

    sys.exit(a.fn(a))

if __name__ == "__main__":
    main()
