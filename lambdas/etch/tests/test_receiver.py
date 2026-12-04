import hashlib
import hmac
import importlib
import json
import time

import pytest

SECRET = "test-signing-secret"


@pytest.fixture()
def receiver(monkeypatch):
    import params
    import receiver as mod

    monkeypatch.setattr(params, "get_secret", lambda name: SECRET)
    importlib.reload(mod)
    monkeypatch.setattr(mod, "get_secret", lambda name: SECRET)
    invocations = []
    monkeypatch.setattr(mod.lambda_client, "invoke", lambda **kw: invocations.append(kw))
    mod.invocations = invocations
    return mod


def _request(payload: dict, *, secret=SECRET, ts=None, extra_headers=None):
    body = json.dumps(payload)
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


def test_invalid_signature_rejected(receiver):
    resp = receiver.lambda_handler(_request(_dm(), secret="wrong"), None)
    assert resp["statusCode"] == 401
    assert receiver.invocations == []


def test_old_request_rejected(receiver):
    resp = receiver.lambda_handler(_request(_dm(), ts=int(time.time()) - 600), None)
    assert resp["statusCode"] == 401


def test_owner_dm_dispatched_to_worker(receiver):
    resp = receiver.lambda_handler(_request(_dm()), None)
    assert resp["statusCode"] == 200
    [call] = receiver.invocations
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
])
def test_ignored_events(receiver, payload):
    resp = receiver.lambda_handler(_request(payload), None)
    assert resp["statusCode"] == 200
    assert receiver.invocations == []


def test_slack_retry_is_acknowledged_without_dispatch(receiver):
    resp = receiver.lambda_handler(_request(_dm(), extra_headers={"X-Slack-Retry-Num": "1"}), None)
    assert resp["statusCode"] == 200
    assert receiver.invocations == []


def test_base64_body_supported(receiver):
    import base64
    req = _request(_dm())
    req["body"] = base64.b64encode(req["body"].encode()).decode()
    req["isBase64Encoded"] = True
    assert receiver.lambda_handler(req, None)["statusCode"] == 200
    assert len(receiver.invocations) == 1


def test_fails_closed_without_allowlist(receiver, monkeypatch):
    monkeypatch.setattr(receiver, "ALLOWED_USER_IDS", set())
    receiver.lambda_handler(_request(_dm()), None)
    assert receiver.invocations == []
