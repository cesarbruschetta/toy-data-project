"""
Interpretação dos comandos enviados por DM ao Etch.

v0: regras simples. No passo 2 (IA), esta é a única peça a ser trocada — um modelo
interpreta o texto e devolve o mesmo `Command`, e o resto do fluxo não muda.
"""

import re
import unicodedata
from dataclasses import dataclass

# O caminho quente guarda 48h (TTL) — não adianta pedir mais que isso
MAX_HOURS = 48
DEFAULT_HOURS = 24

HELP_WORDS = {"", "ajuda", "help", "?", "comandos", "oi", "ola"}
NOW_WORDS = {"agora", "now", "ultima", "ultimas", "ultima leitura", "status"}
CHART_WORDS = {"grafico", "graficos", "graph", "chart", "plot"}


@dataclass(frozen=True)
class Command:
    kind: str  # help | now | chart | unknown | invalid
    sensor: str | None = None
    hours: int = DEFAULT_HOURS
    error: str | None = None


def _normalize(text: str) -> str:
    text = re.sub(r"<@[A-Z0-9]+>", " ", text or "")  # remove menções ao bot
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", text).strip().lower()


def parse(text: str) -> Command:
    norm = _normalize(text)

    if norm in HELP_WORDS:
        return Command("help")
    if norm in NOW_WORDS:
        return Command("now")

    tokens = norm.split(" ")
    if tokens[0] not in CHART_WORDS:
        return Command("unknown")

    hours, sensor = DEFAULT_HOURS, None
    for token in tokens[1:]:
        match = re.fullmatch(r"(\d{1,3})h", token)
        if match:
            hours = int(match.group(1))
        elif re.fullmatch(r"[a-z0-9_\-]{1,64}", token):
            sensor = token
        else:
            return Command("invalid", error=f"não entendi `{token}`")

    if not 1 <= hours <= MAX_HOURS:
        return Command("invalid", error=f"o período vai de 1h a {MAX_HOURS}h")
    return Command("chart", sensor=sensor, hours=hours)


HELP_TEXT = (
    "*Oi, eu sou o Etch* :chart_with_upwards_trend: — desenho os dados dos sensores.\n"
    "• `gráfico` ou `gráfico 24h` — temperatura e umidade de todos os sensores\n"
    "• `gráfico buzz` — só um sensor (combina com o período: `gráfico buzz 6h`)\n"
    f"• `agora` — última leitura de cada sensor\n"
    f"• `ajuda` — esta mensagem\n"
    f"_Período de 1h a {MAX_HOURS}h (dados em tempo real do caminho quente)._"
)
