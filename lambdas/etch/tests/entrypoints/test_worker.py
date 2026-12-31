"""Worker completo, do evento ao HTTP do Slack: DynamoDB e SSM no moto, gráfico de verdade."""

import time
import urllib.parse

import boto3
import pytest
from moto import mock_aws

TOKEN_PARAM = "/test/etch/slack-bot-token"


@pytest.fixture()
def table(monkeypatch):
    monkeypatch.setenv("HOT_TABLE_NAME", "hot")
    monkeypatch.setenv("SLACK_BOT_TOKEN_PARAM", TOKEN_PARAM)
    monkeypatch.setenv("DISPLAY_TIMEZONE", "America/Sao_Paulo")
    with mock_aws():
        boto3.client("ssm").put_parameter(Name=TOKEN_PARAM, Value="xoxb-test", Type="SecureString")
        table = boto3.resource("dynamodb").create_table(
            TableName="hot",
            KeySchema=[{"AttributeName": "sensor_id", "KeyType": "HASH"},
                       {"AttributeName": "ts", "KeyType": "RANGE"}],
            AttributeDefinitions=[{"AttributeName": "sensor_id", "AttributeType": "S"},
                                  {"AttributeName": "ts", "AttributeType": "N"}],
            BillingMode="PAY_PER_REQUEST",
        )
        now_ms = int(time.time() * 1000)
        for sensor in ("sala", "quarto-bebe"):
            for minutes in (3, 2, 1):
                table.put_item(Item={"sensor_id": sensor, "ts": now_ms - minutes * 60_000,
                                     "temperature": 20 + minutes, "humidity": 50})
        yield table


@pytest.fixture()
def worker(table, slack_api, load_entrypoint):
    return load_entrypoint("worker")


def _form(request):
    return {key: values[0] for key, values in urllib.parse.parse_qs(request.data.decode()).items()}


def test_now(worker, slack_api):
    assert worker.lambda_handler({"channel": "D1", "text": "agora"}, None) == {"handled": "now"}
    [request] = slack_api.requests
    assert request.get_header("Authorization") == "Bearer xoxb-test"
    form = _form(request)
    lines = form["text"].splitlines()
    assert form["channel"] == "D1"
    assert [line.split(" · ")[0] for line in lines] == ["*quarto-bebe*: 21,0 °C", "*sala*: 21,0 °C"]


def test_chart_is_drawn_and_uploaded(worker, slack_api):
    slack_api.responses = [{"ok": True, "upload_url": "https://files.slack.com/upload/v1/abc", "file_id": "F1"}]
    assert worker.lambda_handler({"channel": "D1", "text": "gráfico sala 6h"}, None) == {"handled": "chart"}

    _, upload, complete = slack_api.requests
    assert upload.data.startswith(b"\x89PNG")
    form = _form(complete)
    assert form["channel_id"] == "D1"
    assert form["initial_comment"].startswith("*sala*: 21,0 °C agora (mín 21,0 · máx 23,0 · média 22,0)")


def test_error_is_reported_to_the_user(worker, table, slack_api):
    table.delete()
    with pytest.raises(Exception, match="ResourceNotFoundException"):
        worker.lambda_handler({"channel": "D1", "text": "gráfico"}, None)
    [request] = slack_api.requests
    assert _form(request)["text"].startswith(":warning:")
