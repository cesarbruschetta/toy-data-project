from datetime import datetime, timezone
from zoneinfo import ZoneInfo

import pytest

from etch.adapters.outbound.slack_replier import SlackReplier
from etch.domain.reading import Reading, Summary

TS = 1_700_000_000_000  # 14/11/2023 19:13 em São Paulo


class FakeClient:
    def __init__(self):
        self.messages, self.uploads = [], []

    def post_message(self, channel, text):
        self.messages.append((channel, text))

    def upload_png(self, channel, png, **details):
        self.uploads.append((channel, png, details))


@pytest.fixture()
def client():
    return FakeClient()


@pytest.fixture()
def replier(client):
    return SlackReplier(client, "D1", ZoneInfo("America/Sao_Paulo"))


def test_help_and_not_understood(replier, client):
    replier.help()
    replier.not_understood()
    (_, help_text), (_, not_understood) = client.messages
    assert "gráfico" in help_text
    assert not_understood.startswith("Não entendi") and not_understood.endswith(help_text)


def test_invalid(replier, client):
    replier.invalid("não entendi `x!`")
    assert client.messages == [("D1", "Hmm, não entendi `x!`. Mande `ajuda` para ver os comandos.")]


def test_latest_one_line_per_sensor(replier, client):
    replier.latest({
        "woody": Reading(TS, temperature=24.5, humidity=60, pressure=1013.2),
        "buzz": Reading(TS, humidity=50),
    })
    assert client.messages == [(
        "D1",
        "*woody*: 24,5 °C · 60,0% umidade · 1013,2 hPa · às 14/11 19:13\n*buzz* · 50,0% umidade · às 14/11 19:13",
    )]


@pytest.mark.parametrize("sensor,text", [
    (None, "Nenhuma leitura nas últimas 24h."),
    ("buzz", "Nenhuma leitura nas últimas 24h para o sensor `buzz`."),
])
def test_no_readings(replier, client, sensor, text):
    replier.no_readings(24, sensor)
    assert client.messages == [("D1", text)]


def test_chart_with_summary_sorted_by_sensor(replier, client):
    summary = Summary(current=21, minimum=20, maximum=22, mean=21, humidity=61, ts_ms=TS + 120_000)
    without_humidity = Summary(current=18, minimum=18, maximum=18, mean=18, humidity=None, ts_ms=TS)
    now = datetime(2023, 11, 14, 22, 30, tzinfo=timezone.utc)

    replier.chart(b"png", {"woody": without_humidity, "buzz": summary}, 24, now)

    assert client.uploads == [("D1", b"png", {
        "filename": "sensores-20231114-1930.png",
        "title": "Sensores — últimas 24h",
        "comment": "*buzz*: 21,0 °C agora (mín 20,0 · máx 22,0 · média 21,0) · 61,0% umidade · 19:15\n"
                   "*woody*: 18,0 °C agora (mín 18,0 · máx 18,0 · média 18,0) · 19:13",
    })]


def test_failure(replier, client):
    replier.failure()
    assert client.messages[0][1].startswith(":warning:")
