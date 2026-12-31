from pathlib import Path

import pytest
from pydantic import ValidationError

from lenny.settings import Settings, SettingsError, load_settings

SENSOR = {"mac": "a4:c1:38:00:00:01", "sensor_id": "sala-mijia"}
VALID = {"api_url": "https://example.test/temperature", "sensors": [SENSOR]}


def test_normalizes_mac_and_applies_defaults():
    settings = Settings.model_validate(VALID)
    assert settings.sensor_by_mac == {"A4:C1:38:00:00:01": "sala-mijia"}
    assert str(settings.api_url) == "https://example.test/temperature"
    assert (settings.send_interval_s, settings.max_reading_age_s) == (30, 300)


@pytest.mark.parametrize(
    "change",
    [
        {"api_url": ""},
        {"api_url": "andy-api/temperature"},
        {"sensors": []},
        {"sensors": [{"mac": "A4:C1:38", "sensor_id": "sala-mijia"}]},
        {"sensors": [{"mac": "A4:C1:38:00:00:01", "sensor_id": "Sala Mijia"}]},
        {"sensors": [SENSOR, {**SENSOR, "mac": SENSOR["mac"].upper(), "sensor_id": "outro"}]},
        {"sensors": [SENSOR, {**SENSOR, "mac": "A4:C1:38:00:00:02"}]},
        {"send_interval_s": 0},
        {"send_intervall_s": 30},
    ],
)
def test_rejects_invalid_settings(change):
    with pytest.raises(ValidationError):
        Settings.model_validate({**VALID, **change})


@pytest.mark.parametrize(
    ("content", "message"),
    [(None, "não consegui ler"), ("api_url = ", "TOML inválido"), ('api_url = "x"', "sensors: Field required")],
)
def test_load_explains_the_problem(tmp_path, content, message):
    path = tmp_path / "lenny.toml"
    if content is not None:
        path.write_text(content)
    with pytest.raises(SettingsError, match=message):
        load_settings(path)


def test_example_file_is_valid():
    settings = load_settings(Path(__file__).parent.parent / "deploy" / "lenny.example.toml")
    assert sorted(settings.sensor_by_mac.values()) == ["quarto-bebe-mijia", "sala-mijia"]
