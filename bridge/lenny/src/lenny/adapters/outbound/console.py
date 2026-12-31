"""Saída para o log, usada pelo `--dry-run`: mostra o que seria enviado."""

import logging

from ...domain.measurement import Measurement
from .http_api import build_payload

logger = logging.getLogger(__name__)


class ConsolePublisher:
    async def publish(self, sensor_id: str, measurement: Measurement) -> bool:
        logger.info("[dry-run] %s", build_payload(sensor_id, measurement))
        return True
