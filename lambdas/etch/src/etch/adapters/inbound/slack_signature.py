"""
Assinatura das requisições do Slack (HMAC-SHA256).

Docs: https://api.slack.com/authentication/verifying-requests-from-slack
"""

import hashlib
import hmac
import time

# Slack recomenda recusar requisições com mais de 5 minutos (proteção contra replay)
MAX_SIGNATURE_AGE_SECONDS = 300


def verify_signature(signing_secret: str, timestamp: str | None, body: str, signature: str | None,
                     now: float | None = None) -> bool:
    """Valida o header X-Slack-Signature (HMAC-SHA256 de 'v0:<timestamp>:<body>')."""
    if not signing_secret or not timestamp or not signature:
        return False
    try:
        ts = int(timestamp)
    except ValueError:
        return False
    if abs((now if now is not None else time.time()) - ts) > MAX_SIGNATURE_AGE_SECONDS:
        return False
    base = f"v0:{timestamp}:{body}".encode()
    expected = "v0=" + hmac.new(signing_secret.encode(), base, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature)
