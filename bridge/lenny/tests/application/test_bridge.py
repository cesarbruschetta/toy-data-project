"""O caso de uso, com relógio e publicação controlados pelo teste — sem Bluetooth nem rede."""

import asyncio

import pytest

from lenny.application.bridge import Bridge, SensorsSilentError
from lenny.domain.measurement import Measurement

M1, M2 = Measurement(25.0, 50.0), Measurement(25.5, 51.0)


class Bench:
    def __init__(self, **options):
        self.now = 1000.0
        self.published: list[tuple[str, Measurement]] = []
        options = {"send_interval_s": 30, "max_reading_age_s": 300, "restart_after_silence_s": 600} | options
        self.bridge = Bridge(["sala", "quarto"], self, clock=lambda: self.now, **options)

    async def publish(self, sensor_id, measurement) -> bool:
        self.published.append((sensor_id, measurement))
        return True

    def tick(self) -> list[tuple[str, Measurement]]:
        self.published.clear()
        asyncio.run(self.bridge.publish_fresh())
        return list(self.published)


@pytest.fixture
def bench():
    return Bench()


def test_publishes_latest_measurement_of_each_sensor(bench):
    bench.bridge.receive("sala", M1)
    bench.bridge.receive("sala", M2)
    bench.bridge.receive("quarto", M1)
    assert bench.tick() == [("sala", M2), ("quarto", M1)]


def test_stops_publishing_a_silent_sensor_and_resumes(bench, caplog):
    bench.bridge.receive("sala", M1)
    bench.now += 300
    assert bench.tick() == [("sala", M1)]

    bench.now += 1
    assert bench.tick() == []
    assert bench.tick() == []
    assert caplog.text.count("parei de enviar") == 1

    bench.bridge.receive("sala", M1)
    assert bench.tick() == [("sala", M1)]


def test_long_silence_ends_the_process(bench):
    bench.bridge.receive("sala", M1)
    bench.now += 600
    bench.bridge.check_silence()
    bench.now += 1
    with pytest.raises(SensorsSilentError):
        bench.bridge.check_silence()


def test_run_publishes_periodically_until_silence():
    bench = Bench(send_interval_s=0.001, max_reading_age_s=500, restart_after_silence_s=400)

    async def publish(sensor_id, measurement):
        bench.published.append((sensor_id, measurement))
        bench.now += 250  # cada publicação faz o relógio andar
        return True

    bench.publish = publish
    bench.bridge.receive("sala", M1)
    with pytest.raises(SensorsSilentError):
        asyncio.run(asyncio.wait_for(bench.bridge.run(), timeout=1))
    # Publica com 0 e 250 s de silêncio; com 500 s, passa do limite de 400
    assert len(bench.published) == 2
