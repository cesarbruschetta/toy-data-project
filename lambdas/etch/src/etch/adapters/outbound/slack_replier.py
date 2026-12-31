"""Respostas do Etch numa DM do Slack: textos em português e formatação mrkdwn."""

from collections.abc import Mapping
from datetime import datetime, tzinfo

from ...domain.command import MAX_HOURS
from ...domain.reading import Reading, Summary
from .slack_client import SlackClient

HELP_TEXT = (
    "*Oi, eu sou o Etch* :chart_with_upwards_trend: — desenho os dados dos sensores.\n"
    "• `gráfico` ou `gráfico 24h` — temperatura e umidade de todos os sensores\n"
    "• `gráfico buzz` — só um sensor (combina com o período: `gráfico buzz 6h`)\n"
    "• `agora` — última leitura de cada sensor\n"
    "• `ajuda` — esta mensagem\n"
    f"_Período de 1h a {MAX_HOURS}h (dados em tempo real do caminho quente)._"
)


def _fmt(value: float) -> str:
    return f"{value:.1f}".replace(".", ",")


class SlackReplier:
    def __init__(self, client: SlackClient, channel: str, tz: tzinfo):
        self._client = client
        self._channel = channel
        self._tz = tz

    def help(self) -> None:
        self._post(HELP_TEXT)

    def not_understood(self) -> None:
        self._post("Não entendi :thinking_face:\n\n" + HELP_TEXT)

    def invalid(self, error: str) -> None:
        self._post(f"Hmm, {error}. Mande `ajuda` para ver os comandos.")

    def latest(self, readings: Mapping[str, Reading]) -> None:
        self._post("\n".join(self._latest_line(sensor, r) for sensor, r in readings.items()))

    def no_readings(self, hours: int, sensor: str | None = None) -> None:
        target = f" para o sensor `{sensor}`" if sensor else ""
        self._post(f"Nenhuma leitura nas últimas {hours}h{target}.")

    def chart(self, png: bytes, summaries: Mapping[str, Summary], hours: int, now: datetime) -> None:
        self._client.upload_png(
            self._channel,
            png,
            filename=f"sensores-{now.astimezone(self._tz):%Y%m%d-%H%M}.png",
            title=f"Sensores — últimas {hours}h",
            comment="\n".join(self._summary_line(sensor, s) for sensor, s in sorted(summaries.items())),
        )

    def failure(self) -> None:
        self._post(":warning: Algo deu errado ao gerar a resposta. Os detalhes estão nos logs.")

    def _post(self, text: str) -> None:
        self._client.post_message(self._channel, text)

    def _local(self, ts_ms: int) -> datetime:
        return datetime.fromtimestamp(ts_ms / 1000, self._tz)

    def _summary_line(self, sensor: str, s: Summary) -> str:
        line = (
            f"*{sensor}*: {_fmt(s.current)} °C agora "
            f"(mín {_fmt(s.minimum)} · máx {_fmt(s.maximum)} · média {_fmt(s.mean)})"
        )
        if s.humidity is not None:
            line += f" · {_fmt(s.humidity)}% umidade"
        return line + f" · {self._local(s.ts_ms):%H:%M}"

    def _latest_line(self, sensor: str, r: Reading) -> str:
        parts = [f"*{sensor}*: {_fmt(r.temperature)} °C" if r.temperature is not None else f"*{sensor}*"]
        if r.humidity is not None:
            parts.append(f"{_fmt(r.humidity)}% umidade")
        if r.pressure is not None:
            parts.append(f"{_fmt(r.pressure)} hPa")
        parts.append(f"às {self._local(r.ts_ms):%d/%m %H:%M}")
        return " · ".join(parts)
