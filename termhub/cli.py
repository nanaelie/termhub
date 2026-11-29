import argparse
import inspect
import sys

from termhub import __version__, adminfile
from termhub.client import Chat, discover, request_stop
from termhub.config import DEFAULT_MAX, MAX_CLIENTS_LIMIT, TCP_PORT
from termhub.host import start_host

COMMANDS = ("join", "start", "stop", "scan", "-h", "--help", "-v", "--version")


class NoColorArgumentParser(argparse.ArgumentParser):
    def __init__(self, *args, **kwargs):
        if "color" in inspect.signature(argparse.ArgumentParser).parameters:
            kwargs["color"] = False
        super().__init__(*args, **kwargs)


def cmd_start(args):
    try:
        return start_host(args.max, args.name, args.password, args.port, args.bind,
                          args.allow_public, args.nick, args.headless)
    except OSError as e:
        print("Impossible de demarrer le serveur (%s). Un salon tourne peut-etre deja ici." % e)
        return 1


def cmd_scan(args):
    found = discover()
    if not found:
        print("Aucun salon trouve.")
        return 1
    for (ip, port), room in found.items():
        print("%s:%d  '%s'  %d/%d%s" % (ip, port, room["name"], room["users"], room["max"],
                                        "  [mot de passe]" if room["auth"] else ""))
    return 0


def cmd_stop(args):
    try:
        info = adminfile.load()
        request_stop(int(info["port"]), info["token"])
        print("Serveur arrete.")
        return 0
    except Exception:
        print("Aucun serveur termhub local a arreter.")
        return 1


def _choose_room(found):
    keys = list(found)
    if len(keys) == 1:
        return keys[0]
    for number, (ip, port) in enumerate(keys, 1):
        room = found[(ip, port)]
        print("%d) %s  (%s:%d)  %d/%d" % (number, room["name"], ip, port,
                                          room["users"], room["max"]))
    try:
        choice = int(input("Numero du salon : "))
    except (ValueError, EOFError):
        return None
    if not 1 <= choice <= len(keys):
        return None
    return keys[choice - 1]


def _find_or_host(args):
    found = discover()
    if found:
        return found, None
    if args.no_host:
        print("Aucun salon trouve.")
        return None, 1
    print("Aucun salon trouve : demarrage d'un nouveau salon...")
    try:
        return None, start_host(nick=args.nick)
    except OSError:
        found = discover()
        if not found:
            print("Impossible de demarrer ou rejoindre un salon.")
            return None, 1
        return found, None


def cmd_join(args):
    host, port = args.host, args.port
    if not host:
        found, code = _find_or_host(args)
        if found is None:
            return code
        choice = _choose_room(found)
        if choice is None:
            print("Choix invalide.")
            return 1
        host, port = choice
    try:
        chat = Chat(host, port, args.nick)
        chat.connect()
    except (OSError, ConnectionError) as e:
        print("Connexion impossible : %s" % e)
        return 1
    chat.run()
    return 0


def build_parser():
    parser = NoColorArgumentParser(prog="termhub", description="Chat LAN dans le terminal.")
    parser.add_argument("-v", "--version", action="version",
                        version="%(prog)s " + __version__)
    sub = parser.add_subparsers(dest="cmd")

    join = sub.add_parser("join", help="rejoindre un salon (defaut)")
    join.add_argument("--host", help="IP du serveur (sinon decouverte auto)")
    join.add_argument("--port", type=int, default=TCP_PORT)
    join.add_argument("--nick", default="")
    join.add_argument("--no-host", action="store_true",
                      help="ne pas demarrer de salon si aucun trouve")
    join.set_defaults(fn=cmd_join)

    start = sub.add_parser("start", help="demarrer un salon")
    start.add_argument("--max", type=int, default=DEFAULT_MAX,
                       help="connexions max (1-%d)" % MAX_CLIENTS_LIMIT)
    start.add_argument("--name", help="nom du salon")
    start.add_argument("--password", action="store_true",
                       help="demande un mot de passe (ou TERMHUB_PASSWORD)")
    start.add_argument("--port", type=int, default=TCP_PORT)
    start.add_argument("--bind", default="0.0.0.0")
    start.add_argument("--allow-public", action="store_true",
                       help="accepter aussi les IP publiques (deconseille)")
    start.add_argument("--headless", action="store_true", help="serveur seul, sans chat")
    start.add_argument("--nick", default="")
    start.set_defaults(fn=cmd_start)

    sub.add_parser("stop", help="arreter le serveur local").set_defaults(fn=cmd_stop)
    sub.add_parser("scan", help="lister les salons du reseau").set_defaults(fn=cmd_scan)
    return parser


def main(argv=None):
    argv = sys.argv[1:] if argv is None else list(argv)
    if not argv or argv[0] not in COMMANDS:
        argv = ["join"] + argv
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.cmd == "start" and not 1 <= args.max <= MAX_CLIENTS_LIMIT:
        parser.error("--max doit etre entre 1 et %d" % MAX_CLIENTS_LIMIT)
    return args.fn(args)
