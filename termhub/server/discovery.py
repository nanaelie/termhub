import asyncio
import json

from termhub.config import MAGIC


class DiscoveryResponder(asyncio.DatagramProtocol):
    def __init__(self, server):
        self.server = server
        self.transport = None

    def connection_made(self, transport):
        self.transport = transport

    def datagram_received(self, data, addr):
        if data != MAGIC or not self.server.ip_ok(addr[0]):
            return
        try:
            self.transport.sendto(json.dumps(self.server.info()).encode(), addr)
        except Exception:
            pass
