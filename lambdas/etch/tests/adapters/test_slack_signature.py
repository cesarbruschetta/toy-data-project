import hashlib
import hmac

import pytest

from etch.adapters.inbound.slack_signature import verify_signature

SECRET = "8f742231b10e8888abcd99yyyzzz85a5"
NOW = 1_700_000_000


def _sign(body: str, ts: int = NOW, secret: str = SECRET) -> str:
    return "v0=" + hmac.new(secret.encode(), f"v0:{ts}:{body}".encode(), hashlib.sha256).hexdigest()


def test_valid_signature():
    assert verify_signature(SECRET, str(NOW), '{"a":1}', _sign('{"a":1}'), now=NOW)


def test_tampered_body_rejected():
    assert not verify_signature(SECRET, str(NOW), '{"a":2}', _sign('{"a":1}'), now=NOW)


def test_wrong_secret_rejected():
    assert not verify_signature(SECRET, str(NOW), "x", _sign("x", secret="other"), now=NOW)


def test_old_timestamp_rejected_against_replay():
    old = NOW - 301
    assert not verify_signature(SECRET, str(old), "x", _sign("x", ts=old), now=NOW)


@pytest.mark.parametrize("ts,sig", [(None, "v0=abc"), (str(NOW), None), ("not-a-number", "v0=abc")])
def test_missing_or_bad_headers_rejected(ts, sig):
    assert not verify_signature(SECRET, ts, "x", sig, now=NOW)


def test_empty_secret_rejected():
    assert not verify_signature("", str(NOW), "x", _sign("x", secret=""), now=NOW)
