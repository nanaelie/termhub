import getpass
import socket
import threading

from termhub.config import CLIENT_LINE_LIMIT, CONNECT_TIMEOUT, NAME_MAX
from termhub.protocol import decode, encode, proof_for
from termhub.sanitize import clean


class Connection:
    def __init__(self, host, port, nick="", password=None, admin=None, ctl=None):
        self.host = host
        self.port = port
        self.nick = nick or ""
        self.password = password
        self.admin = admin
        self.ctl = ctl
        self.server_name = ""
        self.sock = None
        self.stream = None
        self.send_lock = threading.Lock()

    def recv(self):
        line = self.stream.readline(CLIENT_LINE_LIMIT)
        if not line or not line.endswith(b"\n"):
            return None
        return decode(line)

    def send(self, obj):
        data = encode(obj)
        with self.send_lock:
            self.sock.sendall(data)

    def close(self):
        try:
            self.sock.close()
        except (OSError, AttributeError):
            pass

    def open(self):
        self.sock = socket.create_connection((self.host, self.port), timeout=CONNECT_TIMEOUT)
        try:
            self.sock.settimeout(None)
            self.stream = self.sock.makefile("rb")
            return self._handshake()
        except Exception:
            self.close()
            raise

    def _handshake(self):
        hello = self.recv()
        if not hello:
            raise ConnectionError("pas de reponse du serveur")
        if hello.get("t") == "err":
            raise ConnectionError(clean(hello.get("m"), 200))
        if hello.get("t") != "hello":
            raise ConnectionError("serveur incompatible")
        self.server_name = clean(hello.get("server"), NAME_MAX)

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
            self.close()
            return None
        welcome = self.recv()
        if not welcome:
            raise ConnectionError("connexion fermee par le serveur")
        if welcome.get("t") == "err":
            raise ConnectionError(clean(welcome.get("m"), 200))
        return welcome


def request_stop(port, token):
    Connection("127.0.0.1", port, admin=token, ctl="stop").open()
