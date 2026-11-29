from termhub.config import MAX_MSG, NICK_MAX
from termhub.sanitize import clean


def render(message):
    kind = message.get("t")
    if kind == "msg":
        return "[%s]: %s" % (clean(message.get("from"), NICK_MAX),
                             clean(message.get("text"), MAX_MSG))
    if kind == "me":
        return "* %s %s" % (clean(message.get("from"), NICK_MAX),
                            clean(message.get("text"), MAX_MSG))
    if kind == "dm":
        return "[%s -> vous]: %s" % (clean(message.get("from"), NICK_MAX),
                                     clean(message.get("text"), MAX_MSG))
    if kind == "sys":
        return "** " + clean(message.get("m"), 300)
    if kind == "err":
        return "!! " + clean(message.get("m"), 300)
    if kind == "users":
        users = [clean(u, 40) for u in message.get("users", []) if isinstance(u, str)]
        return "Connectes (%d) : %s" % (len(users), ", ".join(users))
    return None
