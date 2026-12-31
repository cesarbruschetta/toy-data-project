"""Caso de uso do worker: interpretar o pedido, buscar as leituras e responder."""

from collections.abc import Callable
from datetime import datetime, timezone

from ..domain.command import MAX_HOURS, Command
from ..domain.reading import summarize
from .ports import ChartRenderer, CommandInterpreter, ReadingRepository, Replier


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _hours_before(now: datetime, hours: int) -> int:
    return int(now.timestamp() * 1000) - hours * 3600 * 1000


class AnswerRequest:
    def __init__(
        self,
        interpreter: CommandInterpreter,
        repository: ReadingRepository,
        renderer: ChartRenderer,
        clock: Callable[[], datetime] = _utc_now,
    ):
        self._interpreter = interpreter
        self._repository = repository
        self._renderer = renderer
        self._clock = clock

    def __call__(self, text: str, replier: Replier) -> str:
        """Responde ao pedido; devolve o tipo tratado (útil nos logs e testes)."""
        command = self._interpreter.interpret(text)
        match command.kind:
            case "help":
                replier.help()
            case "invalid":
                replier.invalid(command.error or "")
            case "now":
                self._answer_now(replier)
            case "chart":
                self._answer_chart(command, replier)
            case _:
                replier.not_understood()
        return command.kind

    def _answer_now(self, replier: Replier) -> None:
        sensors = self._repository.sensors_since(_hours_before(self._clock(), MAX_HOURS))
        latest = {s: reading for s in sensors if (reading := self._repository.latest(s))}
        if latest:
            replier.latest(latest)
        else:
            replier.no_readings(MAX_HOURS)

    def _answer_chart(self, command: Command, replier: Replier) -> None:
        now = self._clock()
        since = _hours_before(now, command.hours)
        sensors = [command.sensor] if command.sensor else self._repository.sensors_since(since)
        series = {s: readings for s in sensors if (readings := self._repository.readings(s, since))}
        if not series:
            replier.no_readings(command.hours, command.sensor)
            return

        png = self._renderer.render(series, command.hours, now)
        summaries = {s: summary for s, readings in series.items() if (summary := summarize(readings))}
        replier.chart(png, summaries, command.hours, now)
