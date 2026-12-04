from datetime import datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

import pytest

from charts import describe_latest, render_chart, summarize

TZ = ZoneInfo("America/Sao_Paulo")
TS = 1_700_000_000_000  # 14/11/2023 19:13 em São Paulo


def _rows(temps, hums=None):
    hums = hums or [60] * len(temps)
    return [{"ts": Decimal(TS + i * 60_000), "temperature": Decimal(str(t)), "humidity": Decimal(str(h))}
            for i, (t, h) in enumerate(zip(temps, hums))]


def test_render_chart_returns_png():
    pytest.importorskip("matplotlib")
    png = render_chart({"buzz": _rows([20, 21, 22]), "woody": _rows([18, 19, 18.5])}, TZ, 24,
                       datetime(2023, 11, 14, 19, 30, tzinfo=TZ))
    assert png.startswith(b"\x89PNG\r\n\x1a\n")
    assert len(png) > 10_000


def test_summarize_line_per_sensor():
    text = summarize({"buzz": _rows([20, 22, 21], [55, 58, 61])}, TZ)
    assert text == "*buzz*: 21,0 °C agora (mín 20,0 · máx 22,0 · média 21,0) · 61,0% umidade · 19:15"


def test_summarize_skips_sensor_without_temperature():
    assert summarize({"x": [{"ts": TS, "humidity": 50}]}, TZ) == ""


def test_describe_latest():
    item = {"ts": Decimal(TS), "temperature": Decimal("24.5"), "humidity": Decimal("60"), "pressure": Decimal("1013.2")}
    assert describe_latest("woody", item, TZ) == "*woody*: 24,5 °C · 60,0% umidade · 1013,2 hPa · às 14/11 19:13"
