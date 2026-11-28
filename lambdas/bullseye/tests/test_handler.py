"""
Tests for Bullseye Lambda handler (hot path SQS → DynamoDB).
Uses moto to mock DynamoDB — no real AWS calls are made.
"""

import importlib
import json
import os
from decimal import Decimal

import boto3
import pytest
from boto3.dynamodb.conditions import Key
from moto import mock_aws

TABLE_NAME = "toy-data-project-readings-hot"

os.environ.setdefault("HOT_TABLE_NAME", TABLE_NAME)
os.environ.setdefault("TTL_HOURS", "48")
os.environ.setdefault("AWS_DEFAULT_REGION", "us-east-1")
os.environ.setdefault("AWS_ACCESS_KEY_ID", "test")
os.environ.setdefault("AWS_SECRET_ACCESS_KEY", "test")

TS = 1700000000000  # 2023-11-14T22:13:20Z


@pytest.fixture()
def hot_table():
    with mock_aws():
        ddb = boto3.resource("dynamodb", region_name="us-east-1")
        table = ddb.create_table(
            TableName=TABLE_NAME,
            KeySchema=[
                {"AttributeName": "sensor_id", "KeyType": "HASH"},
                {"AttributeName": "ts", "KeyType": "RANGE"},
            ],
            AttributeDefinitions=[
                {"AttributeName": "sensor_id", "AttributeType": "S"},
                {"AttributeName": "ts", "AttributeType": "N"},
            ],
            BillingMode="PAY_PER_REQUEST",
        )

        import bullseye.handler as mod
        importlib.reload(mod)

        yield table


def _reading(sensor_id="buzz", ts=TS, **extra):
    return {"sensor_id": sensor_id, "temperature": 24.5, "humidity": 65.0, "heat_index": 27.75,
            "timestamp": ts, "message_id": f"{sensor_id}-{ts}", **extra}


def _event(*bodies):
    return {"Records": [{"messageId": f"m{i}", "body": b if isinstance(b, str) else json.dumps(b)}
                        for i, b in enumerate(bodies)]}


def _items(table, sensor_id="buzz"):
    return table.query(KeyConditionExpression=Key("sensor_id").eq(sensor_id))["Items"]


class TestWrite:
    def test_reading_written_with_keys_and_values(self, hot_table):
        from bullseye.handler import lambda_handler
        result = lambda_handler(_event(_reading()), None)

        assert result == {"batchItemFailures": []}
        [item] = _items(hot_table)
        assert item["ts"] == TS
        assert item["temperature"] == Decimal("24.5")
        assert item["message_id"] == f"buzz-{TS}"

    def test_ttl_is_ts_plus_48h_in_seconds(self, hot_table):
        from bullseye.handler import lambda_handler
        lambda_handler(_event(_reading()), None)
        [item] = _items(hot_table)
        assert item["expires_at"] == TS // 1000 + 48 * 3600

    def test_optional_fields_only_when_present(self, hot_table):
        from bullseye.handler import lambda_handler
        lambda_handler(_event(_reading(pressure=1013.25)), None)
        [item] = _items(hot_table)
        assert item["pressure"] == Decimal("1013.25")
        assert "altitude" not in item

    def test_integer_values_accepted(self, hot_table):
        from bullseye.handler import lambda_handler
        lambda_handler(_event(_reading(temperature=25)), None)
        [item] = _items(hot_table)
        assert item["temperature"] == 25

    def test_multiple_sensors_partitioned(self, hot_table):
        from bullseye.handler import lambda_handler
        lambda_handler(_event(_reading("buzz"), _reading("woody"), _reading("buzz", TS + 30000)), None)
        assert len(_items(hot_table, "buzz")) == 2
        assert len(_items(hot_table, "woody")) == 1

    def test_last_24h_query_pattern(self, hot_table):
        """O padrão de acesso do chat: Query por sensor com ts >= agora - 24h."""
        from bullseye.handler import lambda_handler
        old, recent = TS - 30 * 3600 * 1000, TS - 3600 * 1000
        lambda_handler(_event(_reading(ts=old), _reading(ts=recent), _reading(ts=TS)), None)
        since = TS - 24 * 3600 * 1000
        items = hot_table.query(KeyConditionExpression=Key("sensor_id").eq("buzz") & Key("ts").gte(since))["Items"]
        assert [i["ts"] for i in items] == [recent, TS]  # ordenado por ts


class TestIdempotency:
    def test_duplicate_in_same_batch_written_once(self, hot_table):
        from bullseye.handler import lambda_handler
        result = lambda_handler(_event(_reading(), _reading()), None)
        assert result == {"batchItemFailures": []}
        assert len(_items(hot_table)) == 1

    def test_redelivery_overwrites_same_item(self, hot_table):
        from bullseye.handler import lambda_handler
        lambda_handler(_event(_reading()), None)
        lambda_handler(_event(_reading()), None)
        assert len(_items(hot_table)) == 1


class TestInvalidMessages:
    def test_invalid_json_reported_as_failure(self, hot_table):
        from bullseye.handler import lambda_handler
        result = lambda_handler(_event("not-json", _reading()), None)
        assert result == {"batchItemFailures": [{"itemIdentifier": "m0"}]}
        assert len(_items(hot_table)) == 1  # a válida foi gravada

    @pytest.mark.parametrize("bad", [
        {"temperature": 20, "timestamp": TS},             # sem sensor_id
        {"sensor_id": "buzz", "temperature": 20},         # sem timestamp
        {"sensor_id": "buzz", "timestamp": "ontem"},      # timestamp inválido
        {"sensor_id": "buzz", "timestamp": True},         # bool não é número
        [1, 2, 3],                                        # não é objeto
    ])
    def test_invalid_payloads_reported(self, hot_table, bad):
        from bullseye.handler import lambda_handler
        result = lambda_handler(_event(bad), None)
        assert result == {"batchItemFailures": [{"itemIdentifier": "m0"}]}

    def test_empty_event(self, hot_table):
        from bullseye.handler import lambda_handler
        assert lambda_handler({"Records": []}, None) == {"batchItemFailures": []}
