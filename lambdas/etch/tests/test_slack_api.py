import hashlib
import hmac
import io
import json
import urllib.parse

import pytest

import slack_api
from slack_api import SlackClient, SlackError, verify_signature

SECRET = "8f742231b10e8888abcd99yyyzzz85a5"
NOW = 1_700_000_000


def _sign(body: str, ts: int = NOW, secret: str = SECRET) -> str:
    return "v0=" + hmac.new(secret.encode(), f"v0:{ts}:{body}".encode(), hashlib.sha256).hexdigest()


class TestVerifySignature:
    def test_valid_signature(self):
        assert verify_signature(SECRET, str(NOW), '{"a":1}', _sign('{"a":1}'), now=NOW)

    def test_tampered_body_rejected(self):
        assert not verify_signature(SECRET, str(NOW), '{"a":2}', _sign('{"a":1}'), now=NOW)

    def test_wrong_secret_rejected(self):
        assert not verify_signature(SECRET, str(NOW), "x", _sign("x", secret="other"), now=NOW)

    def test_old_timestamp_rejected_against_replay(self):
        old = NOW - 301
        assert not verify_signature(SECRET, str(old), "x", _sign("x", ts=old), now=NOW)

    @pytest.mark.parametrize("ts,sig", [(None, "v0=abc"), (str(NOW), None), ("not-a-number", "v0=abc")])
    def test_missing_or_bad_headers_rejected(self, ts, sig):
        assert not verify_signature(SECRET, ts, "x", sig, now=NOW)

    def test_empty_secret_rejected(self):
        assert not verify_signature("", str(NOW), "x", _sign("x", secret=""), now=NOW)


class _FakeResponse(io.BytesIO):
    status = 200

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class TestSlackClient:
    def _install(self, monkeypatch, responses):
        calls = []

        def fake_urlopen(req, timeout):
            calls.append(req)
            return _FakeResponse(json.dumps(responses.pop(0)).encode())

        monkeypatch.setattr(slack_api.urllib.request, "urlopen", fake_urlopen)
        return calls

    def test_post_message_sends_bearer_token(self, monkeypatch):
        calls = self._install(monkeypatch, [{"ok": True}])
        SlackClient("xoxb-test").post_message("D123", "oi")
        req = calls[0]
        assert req.full_url == "https://slack.com/api/chat.postMessage"
        assert req.get_header("Authorization") == "Bearer xoxb-test"
        assert urllib.parse.parse_qs(req.data.decode())["channel"] == ["D123"]

    def test_api_error_raises(self, monkeypatch):
        self._install(monkeypatch, [{"ok": False, "error": "channel_not_found"}])
        with pytest.raises(SlackError, match="channel_not_found"):
            SlackClient("xoxb-test").post_message("D123", "oi")

    def test_upload_png_uses_three_step_flow(self, monkeypatch):
        calls = self._install(monkeypatch, [
            {"ok": True, "upload_url": "https://files.slack.com/upload/v1/abc", "file_id": "F1"},
            {},  # resposta do upload (corpo ignorado)
            {"ok": True},
        ])
        SlackClient("xoxb-test").upload_png("D123", b"\x89PNG", "g.png", "Título", "resumo")

        assert [c.full_url for c in calls] == [
            "https://slack.com/api/files.getUploadURLExternal",
            "https://files.slack.com/upload/v1/abc",
            "https://slack.com/api/files.completeUploadExternal",
        ]
        assert urllib.parse.parse_qs(calls[0].data.decode())["length"] == ["4"]
        assert calls[1].data == b"\x89PNG"
        done = urllib.parse.parse_qs(calls[2].data.decode())
        assert json.loads(done["files"][0]) == [{"id": "F1", "title": "Título"}]
        assert done["channel_id"] == ["D123"]
