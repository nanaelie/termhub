import time

from termhub.config import LOOPBACK_IPS, RATE_BURST, RATE_PER_SEC


class Session:
    __slots__ = ("reader", "writer", "ip", "nick", "admin", "nonce",
                 "tokens", "last", "strikes")

    def __init__(self, reader, writer, ip):
        self.reader = reader
        self.writer = writer
        self.ip = ip
        self.nick = None
        self.admin = False
        self.nonce = None
        self.tokens = float(RATE_BURST)
        self.last = time.monotonic()
        self.strikes = 0

    @property
    def is_loopback(self):
        return self.ip in LOOPBACK_IPS

    def allow(self):
        now = time.monotonic()
        self.tokens = min(RATE_BURST, self.tokens + (now - self.last) * RATE_PER_SEC)
        self.last = now
        if self.tokens >= 1:
            self.tokens -= 1
            return True
        self.strikes += 1
        return False
