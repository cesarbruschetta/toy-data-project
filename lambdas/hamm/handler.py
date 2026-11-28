"""
Hamm Lambda — scheduled SQS drain to S3 data lake (JSON Lines, gzip).

Invocada pelo EventBridge em intervalos configuráveis (var.hamm_schedule_expression).
Drena a fila SQS, agrupa por data de partição e grava um arquivo JSON Lines
comprimido (gzip) por partição por execução no S3 — camada LANDING.
O job Glue Slinky processa a landing e gera a tabela Iceberg `toy_data_raw.sensor_readings`.

Path: landing/<topic>/dt=YYYY-MM-DD/<uuid>.jsonl.gz

Semântica de entrega:
- Mensagens só são removidas da fila depois que o arquivo foi gravado no S3.
- Mensagens com JSON inválido NÃO são removidas: voltam a ficar visíveis após o
  visibility timeout e, depois de `maxReceiveCount` tentativas, vão para a DLQ.
- Duplicatas (SQS é at-least-once) são removidas dentro da execução pelo
  `message_id`; entre execuções, a deduplicação acontece no job Glue (MERGE).
"""

import gzip
import json
import logging
import os
import uuid
from collections import defaultdict
from datetime import datetime, timezone

import boto3
from botocore.exceptions import ClientError

logger = logging.getLogger()
logger.setLevel(logging.INFO)

sqs_client = boto3.client("sqs")
s3_client = boto3.client("s3")

DATA_LAKE_BUCKET = os.environ["DATA_LAKE_BUCKET"]
LANDING_PREFIX = os.environ.get("LANDING_PREFIX", "landing")
TOPIC_PREFIX = os.environ.get("TOPIC_PREFIX", "toydata-topic-temperature-v1")
SQS_QUEUE_URL = os.environ["SQS_QUEUE_URL"]
SQS_BATCH_SIZE = min(int(os.environ.get("SQS_BATCH_SIZE", "10")), 10)
MAX_MESSAGES_PER_RUN = int(os.environ.get("MAX_MESSAGES_PER_RUN", "5000"))

# Para de buscar mensagens quando restar menos que isso do timeout da Lambda,
# garantindo tempo para gravar no S3 e apagar da fila antes de ser interrompida.
TIME_RESERVE_MS = int(os.environ.get("TIME_RESERVE_MS", "60000"))


def _has_time(context) -> bool:
    if context is None or not hasattr(context, "get_remaining_time_in_millis"):
        return True
    return context.get_remaining_time_in_millis() > TIME_RESERVE_MS


def _poll_messages(context) -> list[dict]:
    messages = []
    empty_polls = 0
    while len(messages) < MAX_MESSAGES_PER_RUN and _has_time(context):
        response = sqs_client.receive_message(
            QueueUrl=SQS_QUEUE_URL,
            MaxNumberOfMessages=SQS_BATCH_SIZE,
            WaitTimeSeconds=1,
        )
        batch = response.get("Messages", [])
        if not batch:
            empty_polls += 1
            if empty_polls >= 2:
                break
            continue
        empty_polls = 0
        messages.extend(batch)
    logger.info("Polled %d messages from SQS", len(messages))
    return messages


def _partition_date(payload: dict) -> str:
    ts_ms = payload.get("timestamp")
    if isinstance(ts_ms, (int, float)) and not isinstance(ts_ms, bool):
        try:
            return datetime.fromtimestamp(ts_ms / 1000, tz=timezone.utc).strftime("%Y-%m-%d")
        except (ValueError, OSError, OverflowError):
            pass
    return datetime.now(tz=timezone.utc).strftime("%Y-%m-%d")


def _delete_messages(messages: list[dict]) -> int:
    """Apaga mensagens em lotes de 10, com uma nova tentativa para falhas. Retorna nº de falhas."""
    failed_total = 0
    for i in range(0, len(messages), 10):
        pending = {str(idx): msg["ReceiptHandle"] for idx, msg in enumerate(messages[i : i + 10])}
        for _attempt in range(2):
            if not pending:
                break
            entries = [{"Id": k, "ReceiptHandle": v} for k, v in pending.items()]
            try:
                resp = sqs_client.delete_message_batch(QueueUrl=SQS_QUEUE_URL, Entries=entries)
            except ClientError as exc:
                logger.error("Error deleting SQS batch: %s", exc)
                continue
            failed_ids = {f["Id"] for f in resp.get("Failed", [])}
            pending = {k: v for k, v in pending.items() if k in failed_ids}
        if pending:
            # Serão reentregues e gravadas de novo — o MERGE no Glue deduplica
            logger.warning("Failed to delete %d messages after retry", len(pending))
            failed_total += len(pending)
    return failed_total


def lambda_handler(event: dict, context) -> dict:
    logger.info("Hamm drain started | queue=%s bucket=%s", SQS_QUEUE_URL, DATA_LAKE_BUCKET)

    raw_messages = _poll_messages(context)
    if not raw_messages:
        logger.info("Queue is empty — nothing to process")
        return {"status": "empty", "processed": 0}

    ingested_at = datetime.now(tz=timezone.utc).isoformat()
    partitions: dict[str, list[dict]] = defaultdict(list)
    to_delete: list[dict] = []
    seen_ids: set[str] = set()
    invalid = 0
    duplicates = 0

    for raw_msg in raw_messages:
        try:
            payload = json.loads(raw_msg["Body"])
            if not isinstance(payload, dict):
                raise ValueError("message body is not a JSON object")
        except (json.JSONDecodeError, KeyError, ValueError) as exc:
            # Não apaga: após maxReceiveCount tentativas a SQS move para a DLQ
            logger.error("Invalid message %s: %s", raw_msg.get("MessageId"), exc)
            invalid += 1
            continue

        dedup_key = payload.get("message_id") or raw_msg.get("MessageId")
        if dedup_key in seen_ids:
            duplicates += 1
            to_delete.append(raw_msg)
            continue
        seen_ids.add(dedup_key)

        payload["ingested_at"] = ingested_at
        partitions[_partition_date(payload)].append(payload)
        to_delete.append(raw_msg)

    if not partitions:
        _delete_messages(to_delete)
        return {"status": "empty", "processed": 0, "invalid": invalid}

    files_written = []
    for dt, records in sorted(partitions.items()):
        key = f"{LANDING_PREFIX}/{TOPIC_PREFIX}/dt={dt}/{uuid.uuid4()}.jsonl.gz"
        body = ("\n".join(json.dumps(r, separators=(",", ":")) for r in records) + "\n").encode()
        s3_client.put_object(
            Bucket=DATA_LAKE_BUCKET,
            Key=key,
            Body=gzip.compress(body),
            # Athena/Spark detectam a compressão pela extensão .gz — não usamos
            # Content-Encoding para evitar descompressão dupla em clientes HTTP
            ContentType="application/gzip",
        )
        files_written.append(key)
        logger.info("Wrote %d records to s3://%s/%s", len(records), DATA_LAKE_BUCKET, key)

    delete_failures = _delete_messages(to_delete)

    result = {
        "status": "ok",
        "processed": sum(len(r) for r in partitions.values()),
        "duplicates": duplicates,
        "invalid": invalid,
        "delete_failures": delete_failures,
        "s3_files_written": len(files_written),
        "partitions": sorted(partitions.keys()),
    }
    logger.info("Hamm drain completed | %s", result)
    return result
