from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from etch.adapters.outbound.matplotlib_chart import MatplotlibChartRenderer
from etch.domain.reading import Reading

TS = 1_700_000_000_000


def _readings(*temperatures):
    return [Reading(TS + i * 60_000, temperature=t, humidity=60) for i, t in enumerate(temperatures)]


def test_render_returns_png():
    series = {
        "buzz": _readings(20, 21, 22),
        "woody": [*_readings(18, 19), Reading(TS + 120_000, humidity=50)],  # leitura sem temperatura
    }
    renderer = MatplotlibChartRenderer(ZoneInfo("America/Sao_Paulo"))
    png = renderer.render(series, 24, datetime(2023, 11, 14, 22, 30, tzinfo=timezone.utc))
    assert png.startswith(b"\x89PNG\r\n\x1a\n")
    assert len(png) > 10_000
