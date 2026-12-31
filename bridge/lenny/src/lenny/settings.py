"""Configuração do Lenny, lida de um arquivo TOML (veja deploy/lenny.example.toml)."""

import tomllib
from pathlib import Path
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, PositiveFloat, StringConstraints, ValidationError, model_validator

MacAddress = Annotated[str, StringConstraints(to_upper=True, pattern=r"^([0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}$")]
# O que o Etch aceita em `gráfico <sensor>`
SensorId = Annotated[str, StringConstraints(pattern=r"^[a-z0-9_-]{1,64}$")]


class SettingsError(ValueError):
    pass


class _Model(BaseModel):
    # extra="forbid": um nome de opção digitado errado vira erro, em vez de ser ignorado
    model_config = ConfigDict(frozen=True, extra="forbid")


class SensorSettings(_Model):
    mac: MacAddress
    sensor_id: SensorId


class Settings(_Model):
    api_url: HttpUrl
    sensors: list[SensorSettings] = Field(min_length=1)
    send_interval_s: PositiveFloat = 30
    max_reading_age_s: PositiveFloat = 300
    restart_after_silence_s: PositiveFloat = 600

    @model_validator(mode="after")
    def _sensors_are_unique(self) -> "Settings":
        for field in ("mac", "sensor_id"):
            values = [getattr(sensor, field) for sensor in self.sensors]
            if len(set(values)) < len(values):
                raise ValueError(f"`{field}` repetido em [[sensors]]")
        return self

    @property
    def sensor_by_mac(self) -> dict[str, str]:
        return {sensor.mac: sensor.sensor_id for sensor in self.sensors}


def load_settings(path: Path) -> Settings:
    try:
        with open(path, "rb") as f:
            return Settings.model_validate(tomllib.load(f))
    except OSError as exc:
        raise SettingsError(f"não consegui ler {path}: {exc.strerror}") from exc
    except tomllib.TOMLDecodeError as exc:
        raise SettingsError(f"TOML inválido em {path}: {exc}") from exc
    except ValidationError as exc:
        problems = "; ".join(f"{'.'.join(map(str, e['loc'])) or 'arquivo'}: {e['msg']}" for e in exc.errors())
        raise SettingsError(f"{path}: {problems}") from exc
