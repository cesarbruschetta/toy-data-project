"""
Bullseye Lambda — caminho quente (hot path): SQS → DynamoDB.

Assina o mesmo tópico SNS das leituras (via fila SQS própria) e grava cada leitura
numa tabela DynamoDB com TTL. Serve consultas de baixa latência sobre os dados
recentes (ex.: gráfico das últimas 24h no chat) sem esperar o pipeline em lote
(Hamm → landing → Slinky → Iceberg), que continua sendo a base analítica.

Modelo da tabela:
    PK  sensor_id  (S)
    SK  ts         (N)  Unix ms — o mesmo `timestamp` gerado pela Andy
    expires_at     (N)  Unix s  — atributo de TTL (ts + TTL_HOURS)

"Últimas 24h do sensor X" = Query sensor_id = X AND ts >= agora - 24h.

Entrega:
- Gravar é idempotente: a mesma leitura (mesmo sensor_id + ts) sobrescreve o item igual.
- Mensagens inválidas são reportadas em `batchItemFailures` → a SQS tenta de novo e,
  após maxReceiveCount, move para a DLQ. Erro do DynamoDB falha o lote inteiro.
"""

import json
import logging
import os
from decimal import Decimal

import boto3

logger = logging.getLogger()
logger.setLevel(logging.INFO)

dynamodb = boto3.resource("dynamodb")

TABLE_NAME = os.environ["HOT_TABLE_NAME"]
TTL_HOURS = int(os.environ.get("TTL_HOURS", "48"))

NUMERIC_FIELDS = ("temperature", "humidity", "heat_index", "pressure", "altitude", "temperature_bmp")

table = dynamodb.Table(TABLE_NAME)


class InvalidReading(ValueError):
    pass


def build_item(body: str) -> dict:
    """Converte o corpo da mensagem (JSON publicado pela Andy) no item do DynamoDB."""
    try:
        payload = json.loads(body, parse_float=Decimal)
    except json.JSONDecodeError as exc:
        raise InvalidReading(f"invalid JSON: {exc}") from exc

    if not isinstance(payload, dict):
        raise InvalidReading("body is not a JSON object")

    sensor_id = payload.get("sensor_id")
    ts = payload.get("timestamp")
    if not isinstance(sensor_id, str) or not sensor_id:
        raise InvalidReading("missing sensor_id")
    if isinstance(ts, bool) or not isinstance(ts, (int, Decimal)):
        raise InvalidReading("missing or invalid timestamp")

    ts = int(ts)
    item = {
        "sensor_id": sensor_id,
        "ts": ts,
        "expires_at": ts // 1000 + TTL_HOURS * 3600,
    }
    if isinstance(payload.get("message_id"), str):
        item["message_id"] = payload["message_id"]
    for field in NUMERIC_FIELDS:
        value = payload.get(field)
        if isinstance(value, (int, Decimal)) and not isinstance(value, bool):
            item[field] = Decimal(value) if isinstance(value, int) else value
    return item


def lambda_handler(event: dict, context) -> dict:
    records = event.get("Records", [])
    failures = []
    items = []

    for record in records:
        try:
            items.append(build_item(record["body"]))
        except (InvalidReading, KeyError) as exc:
            logger.error("Invalid reading %s: %s", record.get("messageId"), exc)
            failures.append({"itemIdentifier": record["messageId"]})

    if items:
        # overwrite_by_pkeys evita erro de chave duplicada no mesmo lote
        # (SQS é at-least-once: a mesma leitura pode vir duas vezes)
        with table.batch_writer(overwrite_by_pkeys=["sensor_id", "ts"]) as writer:
            for item in items:
                writer.put_item(Item=item)

    logger.info("Hot path | received=%d written=%d invalid=%d", len(records), len(items), len(failures))
    return {"batchItemFailures": failures}
