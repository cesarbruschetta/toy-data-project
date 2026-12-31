"""Medição de um termômetro e a memória da última medição de cada sensor."""

from dataclasses import dataclass

from .heat_index import heat_index

# Fora destas faixas é dado corrompido, não clima
TEMPERATURE_RANGE = (-40.0, 85.0)
HUMIDITY_RANGE = (0.0, 100.0)


class ImplausibleMeasurementError(ValueError):
    pass


@dataclass(frozen=True)
class Measurement:
    temperature: float
    humidity: float
    battery: float | None = None

    def __post_init__(self):
        if not TEMPERATURE_RANGE[0] <= self.temperature <= TEMPERATURE_RANGE[1]:
            raise ImplausibleMeasurementError(f"temperatura implausível: {self.temperature} °C")
        if not HUMIDITY_RANGE[0] <= self.humidity <= HUMIDITY_RANGE[1]:
            raise ImplausibleMeasurementError(f"umidade implausível: {self.humidity}%")

    @property
    def heat_index(self) -> float:
        return heat_index(self.temperature, self.humidity)


class LatestMeasurements:
    """Última medição de cada sensor. Os horários vêm de um relógio monotônico, em segundos."""

    def __init__(self):
        self._latest: dict[str, tuple[Measurement, float]] = {}

    def record(self, sensor_id: str, measurement: Measurement, now: float) -> None:
        self._latest[sensor_id] = (measurement, now)

    def fresh(self, sensor_id: str, now: float, max_age_s: float) -> Measurement | None:
        """A última medição do sensor, ou None se não existe ou já venceu."""
        if sensor_id not in self._latest:
            return None
        measurement, received_at = self._latest[sensor_id]
        return measurement if now - received_at <= max_age_s else None
