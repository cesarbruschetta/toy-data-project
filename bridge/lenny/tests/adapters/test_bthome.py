import pytest

from lenny.adapters.inbound.bthome import BTHomeError, decode


def test_official_example():
    # Exemplo de https://bthome.io/format/: 25,00 °C e 50,55%
    assert decode(bytes.fromhex("4002C40903BF13")) == {"temperature": 25.0, "humidity": 50.55}


def test_thermometer_advert_with_packet_id_and_battery():
    values = decode(bytes.fromhex("40" "0007" "015D" "022E0A" "033C14"))
    assert values == {"packet_id": 7, "battery": 93, "temperature": 26.06, "humidity": 51.8}


def test_negative_temperature():
    assert decode(bytes.fromhex("40" "020CFE"))["temperature"] == -5.0


def test_stops_at_unknown_object_and_keeps_what_came_before():
    assert decode(bytes.fromhex("40" "02C409" "FE0102")) == {"temperature": 25.0}


@pytest.mark.parametrize(
    "data",
    ["", "20" "02C409", "40" "02C4", "41A47266C95F730011223378237214"],
    ids=["empty", "v1", "truncated", "encrypted"],
)
def test_rejects_invalid_adverts(data):
    with pytest.raises(BTHomeError):
        decode(bytes.fromhex(data))
