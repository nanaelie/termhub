import json
import os
from pathlib import Path

ADMIN_FILE = Path.home() / ".termhub_admin"


# WARNING: le fichier contient le jeton admin du serveur : droits 600 obligatoires.
def write(token, port):
    try:
        fd = os.open(str(ADMIN_FILE), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        try:
            os.write(fd, json.dumps({"token": token, "port": port}).encode())
        finally:
            os.close(fd)
    except OSError:
        pass


def load():
    return json.loads(ADMIN_FILE.read_text())


def remove():
    try:
        ADMIN_FILE.unlink()
    except OSError:
        pass
