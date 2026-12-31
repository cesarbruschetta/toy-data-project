"""Portas: os contratos que os adaptadores usam (entrada) ou implementam (saída)."""

from typing import Protocol

from ..domain.measurement import Measurement


class MeasurementReceiver(Protocol):
    """Entrada: quem lê os sensores entrega aqui cada medição nova."""

    def receive(self, sensor_id: str, measurement: Measurement) -> None: ...


class MeasurementPublisher(Protocol):
    """Saída: para onde as medições vão."""

    async def publish(self, sensor_id: str, measurement: Measurement) -> bool:
        """Publica uma medição. Falha devolve False, sem exceção: a próxima sai em segundos."""
        ...
