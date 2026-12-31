import pytest

from lenny.domain.measurement import ImplausibleMeasurementError, LatestMeasurements, Measurement


# Valores gerados compilando a DHT::computeHeatIndex original (float de 32 bits),
# com um caso em cada ramo da fórmula
@pytest.mark.parametrize(
    ("temperature", "humidity", "expected"),
    [
        (20.0, 50.0, 19.36),
        (24.5, 65.0, 24.70),
        (26.0, 55.0, 26.09),
        (28.0, 90.0, 34.00),
        (33.7, 45.0, 36.23),
        (38.0, 10.0, 34.73),
        (31.5, 54.3, 34.46),
        (-5.0, 80.0, -7.36),
    ],
)
def test_heat_index_matches_firmware(temperature, humidity, expected):
    assert Measurement(temperature, humidity).heat_index == pytest.approx(expected, abs=0.011)


@pytest.mark.parametrize(("temperature", "humidity"), [(120.0, 50.0), (-60.0, 50.0), (25.0, 150.0), (25.0, -1.0)])
def test_rejects_implausible_values(temperature, humidity):
    with pytest.raises(ImplausibleMeasurementError):
        Measurement(temperature, humidity)


def test_latest_measurement_expires():
    latest = LatestMeasurements()
    old, new = Measurement(25.0, 50.0), Measurement(26.0, 50.0)
    assert latest.fresh("sala", now=0, max_age_s=300) is None

    latest.record("sala", old, now=0)
    latest.record("sala", new, now=10)
    assert latest.fresh("sala", now=310, max_age_s=300) == new
    assert latest.fresh("sala", now=311, max_age_s=300) is None
    assert latest.fresh("quarto", now=10, max_age_s=300) is None
