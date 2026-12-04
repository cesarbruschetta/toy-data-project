"""
Etch — receiver: endpoint público (Lambda Function URL) dos eventos do Slack.

Responsabilidades (tudo em < 1s, o Slack exige resposta em até 3s):
1. Validar a assinatura do Slack — qualquer outra requisição recebe 401.
2. Responder ao desafio de verificação da URL (url_verification).
3. Filtrar: só mensagens diretas (DM) do dono, no workspace dele; ignora bots,
   edições e retentativas do Slack.
4. Repassar o pedido para a Lambda worker de forma assíncrona e devolver 200.
"""

import base64
import json
import logging
import os

import boto3

from params import get_secret
from slack_api import verify_signature

logger = logging.getLogger()
logger.setLevel(logging.INFO)

SIGNING_SECRET_PARAM = os.environ["SLACK_SIGNING_SECRET_PARAM"]
WORKER_FUNCTION_NAME = os.environ["WORKER_FUNCTION_NAME"]
ALLOWED_TEAM_ID = os.environ.get("ALLOWED_TEAM_ID", "")
ALLOWED_USER_IDS = {u.strip() for u in os.environ.get("ALLOWED_USER_IDS", "").split(",") if u.strip()}

lambda_client = boto3.client("lambda")


def _response(status: int, body: str = "", content_type: str = "text/plain") -> dict:
    return {"statusCode": status, "headers": {"Content-Type": content_type}, "body": body}


def _is_owner_dm(payload: dict, event: dict) -> bool:
    if event.get("type") != "message" or event.get("channel_type") != "im":
        return False
    # Mensagens do próprio bot, edições, entradas em canal etc. têm bot_id ou subtype
    if event.get("bot_id") or event.get("subtype") or not event.get("text"):
        return False
    if not ALLOWED_TEAM_ID or not ALLOWED_USER_IDS:
        logger.warning("Allowlist not configured — ignoring message from user=%s", event.get("user"))
        return False
    if payload.get("team_id") != ALLOWED_TEAM_ID or event.get("user") not in ALLOWED_USER_IDS:
        # Logar o ID ajuda a descobrir o Member ID certo na primeira configuração
        logger.warning("Ignored DM from team=%s user=%s", payload.get("team_id"), event.get("user"))
        return False
    return True


def lambda_handler(event: dict, context) -> dict:
    headers = {k.lower(): v for k, v in (event.get("headers") or {}).items()}
    body = event.get("body") or ""
    if event.get("isBase64Encoded"):
        body = base64.b64decode(body).decode()

    if not verify_signature(
        get_secret(SIGNING_SECRET_PARAM),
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
    if "x-slack-retry-num" in headers:
        return _response(200)

    if payload.get("type") != "event_callback":
        return _response(200)

    slack_event = payload.get("event") or {}
    if not _is_owner_dm(payload, slack_event):
        return _response(200)

    lambda_client.invoke(
        FunctionName=WORKER_FUNCTION_NAME,
        InvocationType="Event",
        Payload=json.dumps({
            "event_id": payload.get("event_id"),
            "channel": slack_event["channel"],
            "user": slack_event["user"],
            "text": slack_event["text"],
        }).encode(),
    )
    logger.info("Dispatched event %s to worker", payload.get("event_id"))
    return _response(200)
