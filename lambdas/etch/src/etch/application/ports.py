"""Portas de saída: o que os casos de uso precisam, sem dizer quem faz."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from ..domain.command import Command
from ..domain.reading import Reading, Summary


@dataclass(frozen=True)
class IncomingMessage:
    """Mensagem direta recebida no chat."""

    team: str | None
    user: str | None
    channel: str
    text: str
    event_id: str | None


class RequestDispatcher(Protocol):
    def dispatch(self, message: IncomingMessage) -> None:
        """Entrega o pedido para ser respondido depois, sem esperar o resultado."""
        ...


class CommandInterpreter(Protocol):
    """Transforma texto livre em comando. É a peça a trocar por um modelo de IA."""

    def interpret(self, text: str) -> Command: ...


class ReadingRepository(Protocol):
    def sensors_since(self, since_ms: int) -> list[str]: ...

    def readings(self, sensor_id: str, since_ms: int) -> list[Reading]:
        """Leituras a partir de `since_ms`, em ordem cronológica."""
        ...

    def latest(self, sensor_id: str) -> Reading | None: ...


class ChartRenderer(Protocol):
    def render(self, series: Mapping[str, Sequence[Reading]], hours: int, now: datetime) -> bytes:
        """Desenha o gráfico e devolve um PNG."""
        ...


class Replier(Protocol):
    """
    Responde na conversa de onde veio o pedido.

    Os métodos dizem o que responder; o texto e a formatação são do adaptador.
    """

    def help(self) -> None: ...

    def not_understood(self) -> None: ...

    def invalid(self, error: str) -> None: ...

    def latest(self, readings: Mapping[str, Reading]) -> None: ...

    def no_readings(self, hours: int, sensor: str | None = None) -> None: ...

    def chart(self, png: bytes, summaries: Mapping[str, Summary], hours: int, now: datetime) -> None: ...

    def failure(self) -> None: ...
