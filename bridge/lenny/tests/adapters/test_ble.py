import pytest
from conftest import QUARTO, SALA, advertisement, measurement_data

from lenny.adapters.inbound.ble import BleListener
from lenny.domain.measurement import Measurement


class Receiver:
    def __init__(self):
        self.received = []
        self.listener = BleListener({SALA: "sala", QUARTO: "quarto"}, self)

    def receive(self, sensor_id, measurement):
        self.received.append((sensor_id, measurement))

    def advertise(self, *args, **kwargs):
        self.listener.on_advertisement(*advertisement(*args, **kwargs))


@pytest.fixture
def ble():
    return Receiver()


def test_delivers_measurements_of_configured_sensors(ble):
    ble.advertise(SALA, measurement_data(1, 25.0, 50.0))
    ble.advertise(QUARTO.lower(), measurement_data(1, 23.0, 60.0))
    assert ble.received == [("sala", Measurement(25.0, 50.0, 90)), ("quarto", Measurement(23.0, 60.0, 90))]


def test_ignores_other_devices_other_services_and_voltage_adverts(ble):
    ble.advertise("AA:BB:CC:DD:EE:FF", measurement_data(1))
    ble.advertise(SALA, measurement_data(1), uuid="0000181a-0000-1000-8000-00805f9b34fb")
    ble.advertise(SALA, bytes.fromhex("40" "0001" "0C860B"))
    assert ble.received == []


def test_cached_advert_is_not_a_new_measurement(ble):
    # O BlueZ repete o último anúncio quando só o sinal muda: mesmo packet_id
    ble.advertise(SALA, measurement_data(1))
    ble.advertise(SALA, measurement_data(1))
    assert len(ble.received) == 1

    # Mesmo valor com outro packet_id é medição nova
    ble.advertise(SALA, measurement_data(2))
    assert len(ble.received) == 2


@pytest.mark.parametrize(
    ("data", "reason"),
    [(bytes.fromhex("4102C409"), "criptografado"), (measurement_data(1, 120.0), "implausível")],
)
def test_bad_adverts_are_ignored_and_logged_once(ble, caplog, data, reason):
    ble.advertise(SALA, data)
    ble.advertise(SALA, data)
    assert ble.received == []
    assert caplog.text.count(reason) == 1
