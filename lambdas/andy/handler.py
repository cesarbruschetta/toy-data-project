"""
Andy Lambda — IoT sensor data ingestion.

Receives HTTP POST /temperature from API Gateway,
validates the payload and publishes to SNS.

Cada mensagem recebe um `message_id` (UUID) gerado aqui e gravado no corpo.
Ele é a chave de deduplicação usada pelo job Glue ao gravar na tabela Iceberg —
SNS/SQS entregam "at-least-once", então a mesma leitura pode chegar duplicada.
"""

import json
import logging
import os
import time
import uuid

import boto3
from botocore.exceptions import ClientError

logger = logging.getLogger()
logger.setLevel(logging.INFO)

# boto3 respeita AWS_ENDPOINT_URL automaticamente — aponta para LocalStack
# quando a variável está definida, e para a AWS real quando não está.
sns_client = boto3.client("sns")

SNS_TOPIC_ARN = os.environ["SNS_TOPIC_ARN"]

REQUIRED_FIELDS = {"sensor_id", "temperature", "humidity", "heat_index"}
NUMERIC_FIELDS = {"temperature", "humidity", "heat_index", "pressure", "altitude", "temperature_bmp"}
ALLOWED_FIELDS = REQUIRED_FIELDS | NUMERIC_FIELDS


def _response(status_code: int, body: dict, request_id: str) -> dict:
    return {
        "statusCode": status_code,
        "headers": {
            "Content-Type": "application/json",
            "X-Request-Id": request_id,
        },
        "body": json.dumps(body),
    }


def _validate_payload(payload) -> list[str]:
    """Returns a list of validation error messages."""
    if not isinstance(payload, dict):
        return ["Body must be a JSON object"]

    errors = []

    missing = REQUIRED_FIELDS - payload.keys()
    if missing:
        errors.append(f"Missing required fields: {sorted(missing)}")

    for field in sorted(NUMERIC_FIELDS):
        value = payload.get(field)
        # bool é subclasse de int em Python — rejeita explicitamente
        if field in payload and (isinstance(value, bool) or not isinstance(value, (int, float))):
            errors.append(f"Field '{field}' must be a number, got {type(value).__name__}")

    if "sensor_id" in payload and not isinstance(payload["sensor_id"], str):
        errors.append("Field 'sensor_id' must be a string")

    return errors


def lambda_handler(event: dict, context) -> dict:
    http_method = event.get("httpMethod", "")
    path = event.get("path", "")
    request_id = getattr(context, "aws_request_id", None) or str(uuid.uuid4())

    # ── Health check ──────────────────────────────────────────────────────────
    if http_method == "GET" and path == "/health-check":
        return _response(200, {"ping": "OK"}, request_id)

    # ── POST /temperature ─────────────────────────────────────────────────────
    if http_method == "POST" and path == "/temperature":
        raw_body = event.get("body") or ""
        if not raw_body:
            return _response(400, {"error": "Request body is required"}, request_id)

        try:
            payload = json.loads(raw_body)
        except json.JSONDecodeError as exc:
            logger.warning("Invalid JSON body: %s", exc)
            return _response(400, {"error": "Invalid JSON body"}, request_id)

        errors = _validate_payload(payload)
        if errors:
            logger.warning("Payload validation failed: %s", errors)
            return _response(422, {"error": "Validation failed", "details": errors}, request_id)

        message_id = str(uuid.uuid4())

        # Só os campos conhecidos seguem adiante — o schema do data lake é fixo
        message = {
            **{k: v for k, v in payload.items() if k in ALLOWED_FIELDS},
            "message_id": message_id,
            "timestamp": int(time.time() * 1000),  # Unix ms — horário de ingestão
        }

        try:
            sns_client.publish(
                TopicArn=SNS_TOPIC_ARN,
                Message=json.dumps(message),
                MessageAttributes={
                    "sensor_id": {
                        "DataType": "String",
                        "StringValue": payload["sensor_id"],
                    },
                },
            )
        except ClientError as exc:
            logger.error("Failed to publish to SNS: %s", exc)
            return _response(500, {"error": "Failed to process message"}, request_id)

        logger.info(
            "Published message | sensor_id=%s message_id=%s",
            payload["sensor_id"],
            message_id,
        )
        return _response(200, {"status": "OK", "message_id": message_id}, request_id)

    # ── 404 para qualquer outra rota ──────────────────────────────────────────
    return _response(404, {"error": f"Route {http_method} {path} not found"}, request_id)
