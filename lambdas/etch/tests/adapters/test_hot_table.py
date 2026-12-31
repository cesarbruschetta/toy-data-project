from decimal import Decimal

import boto3
import pytest
from moto import mock_aws

from etch.adapters.outbound.hot_table import HotTableRepository
from etch.domain.reading import Reading

TS = 1_700_000_000_000
HOUR = 3600 * 1000


@pytest.fixture()
def table():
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
        yield table


@pytest.fixture()
def repository(table):
    return HotTableRepository(table)


def test_sensors_since(repository):
    assert repository.sensors_since(TS - 24 * HOUR) == ["buzz", "woody"]


def test_readings_filtered_and_ordered(repository):
    assert [r.ts_ms for r in repository.readings("buzz", TS - 24 * HOUR)] == [TS - 2 * HOUR, TS]


def test_latest(repository):
    assert repository.latest("buzz").ts_ms == TS
    assert repository.latest("nobody") is None


def test_item_becomes_reading(table, repository):
    table.put_item(Item={"sensor_id": "rex", "ts": TS, "temperature": Decimal("24.5"), "pressure": Decimal("1013.2"),
                         "humidity": None, "expires_at": 1})
    assert repository.latest("rex") == Reading(ts_ms=TS, temperature=24.5, pressure=1013.2)


def test_follows_pagination():
    class PagedTable:
        def __init__(self):
            self.start_keys = []

        def query(self, ExclusiveStartKey=None, **_):
            self.start_keys.append(ExclusiveStartKey)
            if ExclusiveStartKey is None:
                return {"Items": [{"ts": 1}], "LastEvaluatedKey": "next"}
            return {"Items": [{"ts": 2}]}

    table = PagedTable()
    assert HotTableRepository(table).readings("buzz", 0) == [Reading(1), Reading(2)]
    assert table.start_keys == [None, "next"]
