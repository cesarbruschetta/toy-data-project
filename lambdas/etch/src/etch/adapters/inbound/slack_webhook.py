"""
Entrada do receiver: eventos do Slack que chegam pela Function URL (pública).

Tudo em < 1s, porque o Slack exige resposta em até 3s:
1. Valida a assinatura — qualquer outra requisição recebe 401.
2. Responde ao desafio de verificação da URL (url_verification).
3. Repassa as mensagens diretas ao caso de uso; ignora bots, edições e retentativas.
"""

import base64
import json
import logging
from collections.abc import Callable

from ...application.ports import IncomingMessage
from .slack_signature import verify_signature

logger = logging.getLogger(__name__)


def _response(status: int, body: str = "") -> dict:
    return {"statusCode": status, "headers": {"Content-Type": "text/plain"}, "body": body}


def _direct_message(payload: dict) -> IncomingMessage | None:
    event = payload.get("event") or {}
    if event.get("type") != "message" or event.get("channel_type") != "im":
        return None
    # Mensagens do próprio bot, edições, entradas em canal etc. têm bot_id ou subtype
    if event.get("bot_id") or event.get("subtype") or not event.get("text"):
        return None
    return IncomingMessage(
        team=payload.get("team_id"),
        user=event.get("user"),
        channel=event["channel"],
        text=event["text"],
        event_id=payload.get("event_id"),
    )


class SlackWebhook:
    def __init__(self, signing_secret: Callable[[], str], accept: Callable[[IncomingMessage], bool]):
        self._signing_secret = signing_secret
        self._accept = accept

    def __call__(self, request: dict) -> dict:
        headers = {k.lower(): v for k, v in (request.get("headers") or {}).items()}
        body = request.get("body") or ""
        if request.get("isBase64Encoded"):
            body = base64.b64decode(body).decode()

        if not verify_signature(
            self._signing_secret(),
            headers.get("x-slack-request-timestamp"),
            body,
            headers.get("x-slack-signature"),
        ):
            logger.warning("Rejected request with invalid Slack signature")
            return _response(401, "invalid signature")

        try:
            payload = json.loads(body)
        except json.JSONDecodeError:
            return _response(400, "invalid body")

        if payload.get("type") == "url_verification":
            return _response(200, payload.get("challenge", ""))

        # O Slack reenvia se não receber 200 em 3s; o primeiro envio já foi tratado
        if "x-slack-retry-num" not in headers and payload.get("type") == "event_callback":
            message = _direct_message(payload)
            if message:
                self._accept(message)
        return _response(200)
