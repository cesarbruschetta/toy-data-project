"""Saída para a API (Lambda Andy), no mesmo JSON dos sensores ESP."""

import asyncio
import http.client
import json
import logging
import urllib.error
import urllib.request

from ...domain.measurement import Measurement

logger = logging.getLogger(__name__)

TIMEOUT_S = 10


def build_payload(sensor_id: str, measurement: Measurement) -> dict:
    return {
        "sensor_id": sensor_id,
        "temperature": measurement.temperature,
        "humidity": measurement.humidity,
        "heat_index": measurement.heat_index,
    }


class HttpApiPublisher:
    """
    Publica no `POST /temperature`.

    Não há fila nem reenvio de propósito. A Andy usa o horário de chegada como
    `timestamp`, então uma leitura reenviada depois entraria com a hora errada.
    """

    def __init__(self, api_url: str):
        self._api_url = api_url

    async def publish(self, sensor_id: str, measurement: Measurement) -> bool:
        # A chamada HTTP bloqueia; numa thread, os anúncios continuam chegando
        return await asyncio.to_thread(self._post, build_payload(sensor_id, measurement))

    def _post(self, payload: dict) -> bool:
        request = urllib.request.Request(
            self._api_url,
            data=json.dumps(payload).encode(),
            headers={"Content-Type": "application/json", "User-Agent": "lenny"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=TIMEOUT_S):
                return True
        except urllib.error.HTTPError as exc:
            logger.error("API recusou a leitura de %s: HTTP %d %s", payload["sensor_id"], exc.code, exc.read(300))
        except (OSError, http.client.HTTPException) as exc:
            logger.error("Falha ao enviar a leitura de %s: %s", payload["sensor_id"], exc)
        return False
