import json
import socket
import time

from termhub.config import DISC_PORT, DISCOVERY_WAIT, LOOPBACK_IPS, MAGIC, NAME_MAX
from termhub.netutil import local_ip
from termhub.sanitize import clean


def _targets():
    targets = {"255.255.255.255", "127.0.0.1"}
    ip = local_ip()
    if ip != "127.0.0.1":
        targets.add(".".join(ip.split(".")[:3] + ["255"]))
    return targets


def _parse(data, addr):
    info = json.loads(data.decode("utf-8"))
    port = int(info["port"])
    if not 1 <= port <= 65535:
        return None
    room = {"name": clean(info.get("name"), NAME_MAX) or "?",
            "auth": bool(info.get("auth")),
            "users": int(info.get("users", 0)),
            "max": int(info.get("max", 0))}
    return (addr[0], port), room


def _without_loopback_duplicates(found):
    def signature(port, room):
        return (port, room["name"], room["auth"], room["users"], room["max"])

    remote = {signature(port, room) for (ip, port), room in found.items()
              if ip not in LOOPBACK_IPS}
    return {addr: room for addr, room in found.items()
            if addr[0] not in LOOPBACK_IPS or signature(addr[1], room) not in remote}


def discover(wait=DISCOVERY_WAIT):
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
    sock.settimeout(0.25)
    for target in _targets():
        try:
            sock.sendto(MAGIC, (target, DISC_PORT))
        except OSError:
            pass
    found = {}
    end = time.time() + wait
    while time.time() < end:
        try:
            data, addr = sock.recvfrom(2048)
        except socket.timeout:
            continue
        except OSError:
            break
        try:
            parsed = _parse(data, addr)
        except Exception:
            continue
        if parsed:
            found[parsed[0]] = parsed[1]
    sock.close()
    return _without_loopback_duplicates(found)
