"""
Interpretação dos comandos por regras simples.

No passo 2 (IA), outro adaptador com o mesmo método `interpret` entra no lugar deste:
um modelo lê o texto livre e devolve o mesmo `Command`. O resto do fluxo não muda.
"""

import re
import unicodedata

from ...domain.command import DEFAULT_HOURS, MAX_HOURS, Command

HELP_WORDS = {"", "ajuda", "help", "?", "comandos", "oi", "ola"}
NOW_WORDS = {"agora", "now", "ultima", "ultimas", "ultima leitura", "status"}
CHART_WORDS = {"grafico", "graficos", "graph", "chart", "plot"}


def _normalize(text: str) -> str:
    text = re.sub(r"<@[A-Z0-9]+>", " ", text or "")  # remove menções ao bot
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", text).strip().lower()


class RulesInterpreter:
    def interpret(self, text: str) -> Command:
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
