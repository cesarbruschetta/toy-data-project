from datetime import datetime, timezone

import pytest

from etch.application.answer_request import AnswerRequest
from etch.domain.command import Command
from etch.domain.reading import Reading, summarize

NOW = datetime(2026, 12, 4, 15, 0, tzinfo=timezone.utc)
NOW_MS = int(NOW.timestamp() * 1000)
HOUR = 3600 * 1000


def readings(*hours_ago):
    return [Reading(ts_ms=NOW_MS - h * HOUR, temperature=20 + h, humidity=50) for h in hours_ago]


class InMemoryRepository:
    def __init__(self, data):
        self.data = data  # sensor → leituras em ordem cronológica

    def sensors_since(self, since_ms):
        return sorted(s for s in self.data if self.readings(s, since_ms))

    def readings(self, sensor, since_ms):
        return [r for r in self.data.get(sensor, []) if r.ts_ms >= since_ms]

    def latest(self, sensor):
        return self.data[sensor][-1]


class FakeRenderer:
    def render(self, series, hours, now):
        self.drawn = (dict(series), hours, now)
        return b"png"


class RecordingReplier:
    """Guarda cada resposta como (método, argumentos)."""

    def __init__(self):
        self.replies = []

    def __getattr__(self, name):
        return lambda *args: self.replies.append((name, *args))


def answer(command, data=None):
    class FixedInterpreter:
        def interpret(self, text):
            return command

    renderer, replier = FakeRenderer(), RecordingReplier()
    use_case = AnswerRequest(FixedInterpreter(), InMemoryRepository(data or {}), renderer, clock=lambda: NOW)
    assert use_case("qualquer texto", replier) == command.kind
    [reply] = replier.replies
    return reply, renderer


@pytest.mark.parametrize("command,expected", [
    (Command("help"), ("help",)),
    (Command("unknown"), ("not_understood",)),
    (Command("invalid", error="não entendi `x`"), ("invalid", "não entendi `x`")),
])
def test_simple_replies(command, expected):
    assert answer(command)[0] == expected


def test_now_replies_latest_of_each_recent_sensor():
    data = {"woody": readings(2, 1), "buzz": readings(47), "old": readings(49)}
    reply, _ = answer(Command("now"), data)
    assert reply == ("latest", {"buzz": data["buzz"][-1], "woody": data["woody"][-1]})


def test_now_without_readings():
    assert answer(Command("now"))[0] == ("no_readings", 48)


def test_chart_of_all_sensors_in_the_period():
    data = {"buzz": readings(30, 2, 1), "woody": readings(3), "old": readings(25)}
    reply, renderer = answer(Command("chart", hours=24), data)

    series = {"buzz": data["buzz"][1:], "woody": data["woody"]}
    assert renderer.drawn == (series, 24, NOW)
    assert reply == ("chart", b"png", {s: summarize(r) for s, r in series.items()}, 24, NOW)


def test_chart_of_a_single_sensor():
    data = {"buzz": readings(1), "woody": readings(1)}
    _, renderer = answer(Command("chart", sensor="buzz", hours=6), data)
    assert renderer.drawn == ({"buzz": data["buzz"]}, 6, NOW)


def test_chart_summary_skips_sensor_without_temperature():
    data = {"buzz": readings(1), "x": [Reading(ts_ms=NOW_MS, humidity=50)]}
    (_, _, summaries, *_), renderer = answer(Command("chart"), data)
    assert list(summaries) == ["buzz"]
    assert set(renderer.drawn[0]) == {"buzz", "x"}


@pytest.mark.parametrize("sensor", ["buzz", None])
def test_chart_without_readings(sensor):
    reply, renderer = answer(Command("chart", sensor=sensor, hours=12))
    assert reply == ("no_readings", 12, sensor)
    assert not hasattr(renderer, "drawn")
