"""Montagem completa: anúncio simulado entra, POST sai. Só o rádio é falso."""

import pytest
from bleak.exc import BleakError
from conftest import SALA, advertisement, measurement_data

from lenny.cli import main


@pytest.fixture
def config(tmp_path, api):
    path = tmp_path / "lenny.toml"
    path.write_text(f"""
api_url = "{api.url}"
send_interval_s = 0.02
restart_after_silence_s = 0.2
[[sensors]]
mac = "{SALA}"
sensor_id = "sala-mijia"
""")
    return ["--config", str(path)]


@pytest.fixture
def radio(monkeypatch):
    class FakeScanner:
        def __init__(self, callback):
            self._callback = callback

        async def start(self):
            self._callback(*advertisement(SALA, measurement_data(1, 23.0, 60.0)))

        async def stop(self):
            pass

    monkeypatch.setattr("lenny.adapters.inbound.ble.BleakScanner", FakeScanner)
    return FakeScanner


def test_advert_becomes_post_and_silence_ends_with_error(config, radio, api):
    assert main(config) == 1
    assert len(api.received) >= 2
    assert api.received[0][2]["sensor_id"] == "sala-mijia"


def test_dry_run_does_not_post(config, radio, api, caplog):
    caplog.set_level("INFO")
    assert main([*config, "--dry-run"]) == 1
    assert api.received == []
    assert "[dry-run]" in caplog.text


def test_bluetooth_unavailable_ends_with_error(config, radio, monkeypatch):
    async def start(self):
        raise BleakError("no adapter")

    monkeypatch.setattr(radio, "start", start)
    assert main(config) == 1


def test_missing_config_ends_with_error(tmp_path):
    assert main(["--config", str(tmp_path / "nao-existe.toml")]) == 2
