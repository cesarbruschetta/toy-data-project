"""Peças comuns: anúncios simulados (com as classes reais do bleak) e uma API local."""

import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
from bleak.backends.device import BLEDevice
from bleak.backends.scanner import AdvertisementData

from lenny.adapters.inbound.bthome import SERVICE_UUID

SALA = "A4:C1:38:00:00:01"
QUARTO = "A4:C1:38:00:00:02"


def measurement_data(packet_id, temperature=25.0, humidity=50.0) -> bytes:
    return (
        bytes([0x40, 0x00, packet_id, 0x01, 90])
        + b"\x02" + round(temperature * 100).to_bytes(2, "little", signed=True)
        + b"\x03" + round(humidity * 100).to_bytes(2, "little")
    )


def advertisement(address, data, uuid=SERVICE_UUID) -> tuple[BLEDevice, AdvertisementData]:
    return (
        BLEDevice(address, None, None),
        AdvertisementData(None, {}, {uuid: data}, [], None, -60, ()),
    )


@pytest.fixture
def api():
    """Servidor HTTP local que guarda o que recebeu e responde o status escolhido."""

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            body = self.rfile.read(int(self.headers["Content-Length"]))
            self.server.received.append((self.path, self.headers["Content-Type"], json.loads(body)))
            self.send_response(self.server.status)
            self.end_headers()
            self.wfile.write(b"{}")

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    server.received, server.status = [], 200
    server.url = f"http://127.0.0.1:{server.server_port}/temperature"
    threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()
    yield server
    server.shutdown()
    server.server_close()
