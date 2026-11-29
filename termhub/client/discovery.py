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
    instance = info.get("id")
    return (addr[0], port), room, instance if isinstance(instance, str) else ""


def _register(found, instances, key, room, instance):
    if instance:
        previous = instances.get(instance)
        if previous:
            if previous[0] not in LOOPBACK_IPS or key[0] in LOOPBACK_IPS:
                return
            found.pop(previous, None)
        instances[instance] = key
    found[key] = room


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
    instances = {}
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
            _register(found, instances, *parsed)
    sock.close()
    return found
