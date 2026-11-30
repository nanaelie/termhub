import _thread
import shutil
import sys
import threading
import time

from termhub.client import commands
from termhub.client.connection import Connection
from termhub.client.render import render
from termhub.config import NICK_MAX, PING_INTERVAL
from termhub.sanitize import clean

try:
    # WARNING: l'import de readline active l'edition de ligne de input() ; absent sous certains Windows.
    import readline
    READLINE_AVAILABLE = True
except ImportError:
    READLINE_AVAILABLE = False


class Chat:
    def __init__(self, host, port, nick="", password=None, admin=None):
        self.conn = Connection(host, port, nick, password, admin)
        self.nick = nick or ""
        self.alive = False
        self.is_admin = False
        self.print_lock = threading.Lock()

    def connect(self):
        welcome = self.conn.open()
        self.nick = clean(welcome.get("nick"), NICK_MAX)
        self.is_admin = bool(welcome.get("admin"))
        self.alive = True
        if welcome.get("notice"):
            self.show("!! " + clean(welcome["notice"], 200))
        users = [clean(u, NICK_MAX) for u in welcome.get("users", []) if isinstance(u, str)]
        print("Connecte a '%s' en tant que [%s]." % (self.conn.server_name, self.nick))
        print("Utilisateurs : %s" % ", ".join(users))

    def show(self, text):
        with self.print_lock:
            cols = shutil.get_terminal_size((80, 20)).columns - 1
            line = time.strftime("%H:%M ") + text
            sys.stdout.write("\r" + line + " " * max(0, cols - len(line)) + "\n> ")
            sys.stdout.flush()

    def reader(self):
        while self.alive:
            message = self.conn.recv()
            if message is None:
                break
            line = render(message)
            if line:
                self.show(line)
        if self.alive:
            self.alive = False
            print("\nConnexion perdue. (appuyez sur Entree si le terminal ne se ferme pas)")
            _thread.interrupt_main()

    def pinger(self):
        while self.alive:
            time.sleep(PING_INTERVAL)
            try:
                self.conn.send({"t": "ping"})
            except OSError:
                return

    def help(self):
        print(commands.HELP_TEXT)
        if self.is_admin:
            print(commands.ADMIN_HELP_TEXT)

    def command(self, line):
        name, rest = commands.parse(line)
        if name in commands.QUIT:
            return False
        if name in commands.HELP:
            self.help()
            return True
        message = commands.build_message(name, rest)
        if message is None:
            print("!! Commande inconnue. Tapez /help")
        else:
            self.conn.send(message)
        return True

    def run(self):
        if not READLINE_AVAILABLE:
            print("Attention : readline est indisponible. L'edition de la ligne de commande "
                  "peut etre limitee : retour arriere et deplacements du curseur peuvent ne "
                  "pas fonctionner correctement.", file=sys.stderr)
        threading.Thread(target=self.reader, daemon=True).start()
        threading.Thread(target=self.pinger, daemon=True).start()
        print("Tapez /help pour les commandes, /q pour quitter.")
        try:
            while self.alive:
                try:
                    line = input("[%s] >> " % self.nick)
                except EOFError:
                    break
                line = line.strip()
                if not line:
                    continue
                if line.startswith("/"):
                    if not self.command(line):
                        break
                else:
                    self.conn.send({"t": "msg", "text": line})
        except (KeyboardInterrupt, OSError):
            pass
        finally:
            was_alive = self.alive
            self.alive = False
            if was_alive:
                try:
                    self.conn.send({"t": "quit"})
                except OSError:
                    pass
            self.conn.close()
            print("Deconnecte.")
