"""Entrada por Bluetooth: transforma anúncios BLE em medições para a aplicação."""

import asyncio
import logging
from collections.abc import Mapping

from bleak import BleakScanner

from ...application.ports import MeasurementReceiver
from ...domain.measurement import ImplausibleMeasurementError, Measurement
from . import bthome

logger = logging.getLogger(__name__)


class BleListener:
    """
    Escuta os termômetros configurados enquanto o bloco `async with` estiver aberto.

    O BlueZ guarda o último anúncio em cache e avisa o bleak a cada mudança de sinal,
    mesmo sem dado novo. Por isso só vira medição o anúncio com outro `packet_id`.
    """

    def __init__(self, sensors: Mapping[str, str], receiver: MeasurementReceiver):
        self._sensors = sensors  # endereço Bluetooth → sensor_id
        self._receiver = receiver
        self._last_packet: dict[str, float] = {}
        self._warned: set[str] = set()
        self._scanner: BleakScanner | None = None

    async def __aenter__(self) -> "BleListener":
        self._scanner = BleakScanner(self.on_advertisement)
        await self._scanner.start()
        return self

    async def __aexit__(self, *exc_info) -> None:
        await self._scanner.stop()

    def on_advertisement(self, device, advertisement) -> None:
        """Callback do bleak, chamado para todo aparelho BLE por perto."""
        sensor_id = self._sensors.get(device.address.upper())
        data = advertisement.service_data.get(bthome.SERVICE_UUID)
        if sensor_id is None or data is None:
            return

        try:
            values = bthome.decode(data)
            # O pvvx alterna este anúncio com outro, só com a tensão da bateria
            if "temperature" not in values or "humidity" not in values:
                return
            measurement = Measurement(values["temperature"], values["humidity"], values.get("battery"))
        except (bthome.BTHomeError, ImplausibleMeasurementError) as exc:
            if sensor_id not in self._warned:  # uma vez só: repete a cada poucos segundos
                self._warned.add(sensor_id)
                logger.warning("Anúncio ignorado de %s: %s", sensor_id, exc)
            return

        packet_id = values.get("packet_id")
        if packet_id is not None:
            if self._last_packet.get(sensor_id) == packet_id:
                return
            self._last_packet[sensor_id] = packet_id

        self._receiver.receive(sensor_id, measurement)


async def scan(seconds: float) -> dict[str, str]:
    """Lista os termômetros BTHome por perto — para descobrir os endereços."""
    found: dict[str, str] = {}

    def on_advertisement(device, advertisement) -> None:
        data = advertisement.service_data.get(bthome.SERVICE_UUID)
        if data is None:
            return
        name = advertisement.local_name or "?"
        try:
            values = bthome.decode(data)
        except bthome.BTHomeError as exc:
            found.setdefault(device.address, f"{name} — {exc}")
            return
        if "temperature" in values:
            found[device.address] = (
                f"{name} — {values['temperature']} °C, {values.get('humidity', '?')}%, "
                f"bateria {values.get('battery', '?')}%, sinal {advertisement.rssi} dBm"
            )

    async with BleakScanner(on_advertisement):
        await asyncio.sleep(seconds)
    return found
