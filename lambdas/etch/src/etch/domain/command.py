"""O que se pode pedir ao Etch, seja qual for a forma de interpretar o texto."""

from dataclasses import dataclass
from typing import Literal

# O caminho quente guarda 48h (TTL) — não adianta pedir mais que isso
MAX_HOURS = 48
DEFAULT_HOURS = 24


@dataclass(frozen=True)
class Command:
    kind: Literal["help", "now", "chart", "unknown", "invalid"]
    sensor: str | None = None
    hours: int = DEFAULT_HOURS
    error: str | None = None
