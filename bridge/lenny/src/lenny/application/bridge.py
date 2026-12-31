"""
Caso de uso: receber medições dos sensores e publicá-las em intervalo fixo.

Receber e publicar são independentes: o termômetro mede a cada poucos segundos e a
API recebe no mesmo ritmo dos sensores ESP.
"""

import asyncio
import logging
import time
from collections.abc import Callable, Iterable

from ..domain.measurement import LatestMeasurements, Measurement
from .ports import MeasurementPublisher

logger = logging.getLogger(__name__)


class SensorsSilentError(RuntimeError):
    """
    Nenhum sensor deu sinal por tempo demais.

    A origem pode ter travado sem avisar (o bleak não percebe se o Bluetooth do
    sistema cair). O processo termina e o systemd o inicia de novo.
    """


class Bridge:
    def __init__(
        self,
        sensor_ids: Iterable[str],
        publisher: MeasurementPublisher,
        *,
        send_interval_s: float,
        max_reading_age_s: float,
        restart_after_silence_s: float,
        clock: Callable[[], float] = time.monotonic,
    ):
        self._publisher = publisher
        self._send_interval_s = send_interval_s
        self._max_reading_age_s = max_reading_age_s
        self._restart_after_silence_s = restart_after_silence_s
        self._clock = clock
        self._latest = LatestMeasurements()
        self._last_heard = clock()
        # Só para registrar no log quando um sensor aparece ou some
        self._online = dict.fromkeys(sensor_ids, False)

    def receive(self, sensor_id: str, measurement: Measurement) -> None:
        now = self._clock()
        self._latest.record(sensor_id, measurement, now)
        self._last_heard = now
        if not self._online[sensor_id]:
            self._online[sensor_id] = True
            logger.info(
                "Recebendo %s | %.1f °C, %.1f%%, bateria %s%%",
                sensor_id, measurement.temperature, measurement.humidity,
                "?" if measurement.battery is None else measurement.battery,
            )

    async def publish_fresh(self) -> None:
        """Publica a última medição de cada sensor, se ainda estiver válida."""
        for sensor_id, online in self._online.items():
            measurement = self._latest.fresh(sensor_id, self._clock(), self._max_reading_age_s)
            if measurement is not None:
                await self._publisher.publish(sensor_id, measurement)
            elif online:
                self._online[sensor_id] = False
                logger.warning(
                    "Sem medição nova de %s há mais de %ds — parei de enviar",
                    sensor_id, self._max_reading_age_s,
                )

    def check_silence(self) -> None:
        silence = self._clock() - self._last_heard
        if silence > self._restart_after_silence_s:
            raise SensorsSilentError(f"nenhum sensor ouvido há {silence:.0f}s")

    async def run(self) -> None:
        logger.info("Lenny iniciado | sensores: %s", ", ".join(self._online))
        while True:
            await asyncio.sleep(self._send_interval_s)
            await self.publish_fresh()
            self.check_silence()
