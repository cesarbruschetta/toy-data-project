"""Receiver completo, da requisição HTTP à invocação do worker. Só os clientes AWS são dublês."""

import base64
import hashlib
import hmac
import json
import time

import boto3
import pytest

SECRET = "test-signing-secret"


class FakeAws:
    """Faz o papel dos clientes "ssm" e "lambda"."""

    def __init__(self):
        self.invocations = []

    def get_parameter(self, Name, WithDecryption):
        assert (Name, WithDecryption) == ("/test/etch/slack-signing-secret", True)
        return {"Parameter": {"Value": SECRET}}

    def invoke(self, **kwargs):
        self.invocations.append(kwargs)


@pytest.fixture()
def aws(monkeypatch):
    aws = FakeAws()
    monkeypatch.setattr(boto3, "client", lambda service: aws)
    monkeypatch.setenv("SLACK_SIGNING_SECRET_PARAM", "/test/etch/slack-signing-secret")
    monkeypatch.setenv("WORKER_FUNCTION_NAME", "toy-data-project-etch-worker")
    monkeypatch.setenv("ALLOWED_TEAM_ID", "T0TEAM")
    monkeypatch.setenv("ALLOWED_USER_IDS", "U0OWNER")
    return aws


@pytest.fixture()
def receiver(aws, load_entrypoint):
    return load_entrypoint("receiver")


def _request(payload, *, secret=SECRET, ts=None, extra_headers=None):
    body = payload if isinstance(payload, str) else json.dumps(payload)
    ts = str(ts if ts is not None else int(time.time()))
    sig = "v0=" + hmac.new(secret.encode(), f"v0:{ts}:{body}".encode(), hashlib.sha256).hexdigest()
    headers = {"X-Slack-Request-Timestamp": ts, "X-Slack-Signature": sig, **(extra_headers or {})}
    return {"headers": headers, "body": body, "isBase64Encoded": False}


def _dm(user="U0OWNER", team="T0TEAM", **event_extra):
    return {
        "type": "event_callback",
        "team_id": team,
        "event_id": "Ev123",
        "event": {"type": "message", "channel_type": "im", "channel": "D0DM", "user": user,
                  "text": "gráfico 24h", **event_extra},
    }


def test_url_verification_returns_challenge(receiver):
    resp = receiver.lambda_handler(_request({"type": "url_verification", "challenge": "abc123"}), None)
    assert resp["statusCode"] == 200 and resp["body"] == "abc123"


def test_invalid_signature_rejected(receiver, aws):
    resp = receiver.lambda_handler(_request(_dm(), secret="wrong"), None)
    assert resp["statusCode"] == 401
    assert aws.invocations == []


def test_unsigned_request_rejected(receiver, aws):
    assert receiver.lambda_handler({"body": json.dumps(_dm())}, None)["statusCode"] == 401
    assert aws.invocations == []


def test_old_request_rejected(receiver):
    resp = receiver.lambda_handler(_request(_dm(), ts=int(time.time()) - 600), None)
    assert resp["statusCode"] == 401


def test_invalid_json_rejected(receiver):
    assert receiver.lambda_handler(_request("not json"), None)["statusCode"] == 400


def test_owner_dm_dispatched_to_worker(receiver, aws):
    resp = receiver.lambda_handler(_request(_dm()), None)
    assert resp["statusCode"] == 200
    [call] = aws.invocations
    assert call["FunctionName"] == "toy-data-project-etch-worker"
    assert call["InvocationType"] == "Event"
    assert json.loads(call["Payload"]) == {"event_id": "Ev123", "channel": "D0DM", "user": "U0OWNER",
                                           "text": "gráfico 24h"}


@pytest.mark.parametrize("payload", [
    _dm(user="U0STRANGER"),                 # outro usuário
    _dm(team="T0OTHER"),                    # outro workspace
    _dm(bot_id="B0BOT"),                    # mensagem de bot (inclusive a do próprio Etch)
    _dm(subtype="message_changed"),         # edição
    _dm(channel_type="channel"),            # canal, não DM
    _dm(text=""),                           # sem texto
    {**_dm(), "type": "app_rate_limited"},  # não é um evento
])
def test_ignored_events(receiver, aws, payload):
    resp = receiver.lambda_handler(_request(payload), None)
    assert resp["statusCode"] == 200
    assert aws.invocations == []


def test_slack_retry_is_acknowledged_without_dispatch(receiver, aws):
    resp = receiver.lambda_handler(_request(_dm(), extra_headers={"X-Slack-Retry-Num": "1"}), None)
    assert resp["statusCode"] == 200
    assert aws.invocations == []


def test_base64_body_supported(receiver, aws):
    req = _request(_dm())
    req["body"] = base64.b64encode(req["body"].encode()).decode()
    req["isBase64Encoded"] = True
    assert receiver.lambda_handler(req, None)["statusCode"] == 200
    assert len(aws.invocations) == 1


@pytest.mark.parametrize("variable", ["ALLOWED_TEAM_ID", "ALLOWED_USER_IDS"])
def test_fails_closed_without_allowlist(aws, load_entrypoint, monkeypatch, variable):
    monkeypatch.setenv(variable, "")
    resp = load_entrypoint("receiver").lambda_handler(_request(_dm()), None)
    assert resp["statusCode"] == 200
    assert aws.invocations == []
