import boto3
import pytest
from moto import mock_aws

from store import HotStore

TS = 1_700_000_000_000
HOUR = 3600 * 1000


@pytest.fixture()
def store():
    with mock_aws():
        table = boto3.resource("dynamodb", region_name="us-east-1").create_table(
            TableName="hot",
            KeySchema=[{"AttributeName": "sensor_id", "KeyType": "HASH"},
                       {"AttributeName": "ts", "KeyType": "RANGE"}],
            AttributeDefinitions=[{"AttributeName": "sensor_id", "AttributeType": "S"},
                                  {"AttributeName": "ts", "AttributeType": "N"}],
            BillingMode="PAY_PER_REQUEST",
        )
        for sensor, ts in [("buzz", TS - 30 * HOUR), ("buzz", TS - 2 * HOUR), ("buzz", TS),
                           ("woody", TS - HOUR), ("old", TS - 40 * HOUR)]:
            table.put_item(Item={"sensor_id": sensor, "ts": ts, "temperature": 20})
        yield HotStore(table)


def test_sensors_since(store):
    assert store.sensors_since(TS - 24 * HOUR) == ["buzz", "woody"]


def test_readings_filtered_and_ordered(store):
    assert [int(r["ts"]) for r in store.readings("buzz", TS - 24 * HOUR)] == [TS - 2 * HOUR, TS]


def test_latest(store):
    assert int(store.latest("buzz")["ts"]) == TS
    assert store.latest("nobody") is None
