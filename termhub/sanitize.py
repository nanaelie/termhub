import unicodedata

from termhub.config import NICK_RE, RESERVED


# WARNING: supprime tous les caracteres de controle (ANSI, retours a la ligne, bidi) :
# indispensable contre l'injection dans le terminal, ne pas assouplir.
def clean(value, limit):
    if not isinstance(value, str):
        return ""
    value = "".join(ch for ch in value if unicodedata.category(ch)[0] != "C")
    return value.strip()[:limit]


def valid_nick(value):
    return bool(isinstance(value, str) and NICK_RE.match(value)
                and value.lower() not in RESERVED)
