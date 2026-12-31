"""Leitura de um sensor e o resumo de um período."""

from collections.abc import Sequence
from dataclasses import dataclass


@dataclass(frozen=True)
class Reading:
    ts_ms: int  # Unix ms
    temperature: float | None = None
    humidity: float | None = None
    pressure: float | None = None


@dataclass(frozen=True)
class Summary:
    """Temperatura do período, com a umidade e o horário da última leitura."""

    current: float
    minimum: float
    maximum: float
    mean: float
    humidity: float | None
    ts_ms: int


def summarize(readings: Sequence[Reading]) -> Summary | None:
    """Resume leituras em ordem cronológica. None se nenhuma tem temperatura."""
    temperatures = [r.temperature for r in readings if r.temperature is not None]
    if not temperatures:
        return None
    last = readings[-1]
    return Summary(
        current=temperatures[-1],
        minimum=min(temperatures),
        maximum=max(temperatures),
        mean=sum(temperatures) / len(temperatures),
        humidity=last.humidity,
        ts_ms=last.ts_ms,
    )
