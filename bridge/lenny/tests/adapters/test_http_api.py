import asyncio

from lenny.adapters.outbound.http_api import HttpApiPublisher
from lenny.domain.measurement import Measurement

MEASUREMENT = Measurement(23.0, 60.0, battery=90)


def publish(url) -> bool:
    return asyncio.run(HttpApiPublisher(url).publish("sala-mijia", MEASUREMENT))


def test_posts_the_same_json_as_the_esp_sensors(api):
    assert publish(api.url) is True
    payload = {"sensor_id": "sala-mijia", "temperature": 23.0, "humidity": 60.0, "heat_index": 22.92}
    assert api.received == [("/temperature", "application/json", payload)]


def test_failures_are_logged_not_raised(api, caplog):
    api.status = 422
    assert publish(api.url) is False
    assert "HTTP 422" in caplog.text

    assert publish("http://127.0.0.1:1/temperature") is False
    assert "Falha ao enviar" in caplog.text
