from termhub.config import MAX_MSG, MAX_STRIKES
from termhub.protocol import err
from termhub.sanitize import clean, valid_nick


def _msg(server, session, message, text):
    if text:
        server.broadcast({"t": "msg", "from": session.nick, "text": text}, skip=session)


def _me(server, session, message, text):
    if text:
        server.broadcast({"t": "me", "from": session.nick, "text": text}, skip=session)


def _dm(server, session, message, text):
    if not text:
        return
    target = server.users.get(str(message.get("to", "")).lower())
    if not target or target is session:
        server.send(session, err("Destinataire introuvable."))
        return
    server.send(target, {"t": "dm", "from": session.nick, "text": text})
    server.send(session, {"t": "sys", "m": "(prive -> %s) %s" % (target.nick, text)})


def _nick(server, session, message, text):
    new = message.get("nick")
    if not valid_nick(new):
        server.send(session, err("Pseudo invalide (2-16 car. : lettres, chiffres, _ -)."))
    elif new.lower() in server.users and server.users[new.lower()] is not session:
        server.send(session, err("Pseudo deja pris."))
    else:
        old = session.nick
        del server.users[old.lower()]
        session.nick = new
        server.users[new.lower()] = session
        server.sysmsg("%s s'appelle maintenant %s" % (old, new))


def _list(server, session, message, text):
    names = ["%s (%s)" % (u.nick, u.ip) if session.admin else u.nick
             for u in server.users.values()]
    server.send(session, {"t": "users", "users": names})


def _say(server, session, message, text):
    if text:
        server.sysmsg("[ANNONCE] " + text)


def _stop(server, session, message, text):
    server.sysmsg("Le serveur va s'arreter.")
    server.stop_ev.set()


def _remove(server, session, message, ban):
    target = server.users.get(str(message.get("to", "")).lower())
    if not target:
        server.send(session, err("Utilisateur introuvable."))
        return
    if target.admin:
        server.send(session, err("Impossible sur l'hote."))
        return
    if ban:
        server.banned.add(target.ip)
    verb = "banni" if ban else "expulse"
    server.send(target, err("Vous avez ete %s." % verb))
    server.sysmsg("%s a ete %s" % (target.nick, verb))
    target.writer.close()


def _kick(server, session, message, text):
    _remove(server, session, message, ban=False)


def _ban(server, session, message, text):
    _remove(server, session, message, ban=True)


HANDLERS = {"msg": _msg, "me": _me, "dm": _dm, "nick": _nick, "list": _list}
ADMIN_HANDLERS = {"kick": _kick, "ban": _ban, "say": _say, "stop": _stop}


def dispatch(server, session, message):
    kind = message.get("t")
    if not isinstance(kind, str):
        kind = ""
    if kind == "ping":
        return True
    if kind == "quit":
        return False
    if not session.allow():
        if session.strikes >= MAX_STRIKES:
            server.send(session, err("Flood : vous etes deconnecte."))
            return False
        server.send(session, err("Doucement ! (limite de debit)"))
        return True

    text = clean(message.get("text"), MAX_MSG)
    handler = HANDLERS.get(kind)
    if handler is None:
        handler = ADMIN_HANDLERS.get(kind)
        if handler is not None and not session.admin:
            server.send(session, err("Reserve a l'hote du salon."))
            return True
    if handler is None:
        server.send(session, err("Commande inconnue."))
        return True
    handler(server, session, message, text)
    return True
