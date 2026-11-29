QUIT = ("q", "quit", "exit")
HELP = ("help", "h", "?")

HELP_TEXT = ("Commandes :\n"
             "  /help            cette aide\n"
             "  /list            qui est connecte\n"
             "  /nick <nom>      changer de pseudo\n"
             "  /w <nom> <msg>   message prive\n"
             "  /me <action>     action ('* nom action')\n"
             "  /q               quitter")
ADMIN_HELP_TEXT = "Hote :\n  /kick <nom>   /ban <nom>   /say <annonce>   /stop"


def parse(line):
    command, _, rest = line[1:].partition(" ")
    return command.lower(), rest.strip()


def build_message(command, rest):
    if command in ("list", "who", "users"):
        return {"t": "list"}
    if command == "nick":
        return {"t": "nick", "nick": rest}
    if command == "me":
        return {"t": "me", "text": rest}
    if command in ("w", "msg", "dm"):
        target, _, text = rest.partition(" ")
        return {"t": "dm", "to": target, "text": text}
    if command in ("kick", "ban"):
        return {"t": command, "to": rest}
    if command == "say":
        return {"t": "say", "text": rest}
    if command == "stop":
        return {"t": "stop"}
    return None
