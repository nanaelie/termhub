import asyncio
import getpass
import os
import socket
import threading

from termhub.client import Chat
from termhub.config import DEFAULT_MAX, JOIN_TIMEOUT, STARTUP_TIMEOUT, TCP_PORT
from termhub.netutil import local_ip
from termhub.server import Server


def _resolve_password(ask):
    password = os.environ.get("TERMHUB_PASSWORD") or None
    if ask:
        password = getpass.getpass("Mot de passe du salon (vide = aucun) : ") or None
    return password


def _launch(server):
    ready = threading.Event()
    errors = []

    def runner():
        try:
            asyncio.run(server.run(ready))
        except Exception as e:
            errors.append(e)
            ready.set()

    thread = threading.Thread(target=runner, daemon=True)
    thread.start()
    ready.wait(STARTUP_TIMEOUT)
    if errors:
        raise errors[0]
    return thread


def _wait_headless(server, thread):
    try:
        thread.join()
    except KeyboardInterrupt:
        server.request_stop()
        thread.join(JOIN_TIMEOUT)
    return 0


def _run_with_chat(server, thread, port, nick):
    chat = Chat("127.0.0.1", port, nick, admin=server.token)
    chat.connect()
    chat.run()
    if not server.stopping():
        server.request_stop()
    thread.join(JOIN_TIMEOUT)
    return 0


def start_host(max_clients=DEFAULT_MAX, name=None, ask_password=False, port=TCP_PORT,
               bind="0.0.0.0", allow_public=False, nick="", headless=False):
    password = _resolve_password(ask_password)
    server = Server(name or (socket.gethostname() + "-hub"), max_clients, password,
                    bind, port, allow_public)
    thread = _launch(server)
    ip = local_ip()
    print("Salon '%s' demarre (max %d) sur %s:%d%s" % (
        server.name, max_clients, ip, port, " [protege par mot de passe]" if password else ""))
    print("Les autres lancent simplement :  termhub   (ou termhub join --host %s)" % ip)
    if headless:
        print("Mode serveur seul. Ctrl+C ou 'termhub stop' pour arreter.")
        return _wait_headless(server, thread)
    return _run_with_chat(server, thread, port, nick)
