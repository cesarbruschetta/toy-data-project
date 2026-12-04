"""
Etch — worker: executa o comando e responde na DM do Slack.

Invocada de forma assíncrona pelo receiver com {"channel", "user", "text", "event_id"}.
Lê o caminho quente (DynamoDB), gera o gráfico (matplotlib, via Lambda Layer) e
envia a imagem com um resumo em texto.
"""

import logging
import os
import time
from datetime import datetime
from zoneinfo import ZoneInfo

import boto3

from charts import describe_latest, render_chart, summarize
from commands import HELP_TEXT, parse
from params import get_secret
from slack_api import SlackClient
from store import HotStore

logger = logging.getLogger()
logger.setLevel(logging.INFO)

HOT_TABLE_NAME = os.environ["HOT_TABLE_NAME"]
BOT_TOKEN_PARAM = os.environ["SLACK_BOT_TOKEN_PARAM"]
TIMEZONE = ZoneInfo(os.environ.get("DISPLAY_TIMEZONE", "America/Sao_Paulo"))


def _store() -> HotStore:
    return HotStore(boto3.resource("dynamodb").Table(HOT_TABLE_NAME))


def _client() -> SlackClient:
    return SlackClient(get_secret(BOT_TOKEN_PARAM))


def _now_ms() -> int:
    return int(time.time() * 1000)


def handle(text: str, channel: str, store: HotStore, slack: SlackClient) -> str:
    """Executa o comando; devolve o tipo tratado (útil nos logs e testes)."""
    cmd = parse(text)

    if cmd.kind == "help":
        slack.post_message(channel, HELP_TEXT)
    elif cmd.kind == "unknown":
        slack.post_message(channel, "Não entendi :thinking_face:\n\n" + HELP_TEXT)
    elif cmd.kind == "invalid":
        slack.post_message(channel, f"Hmm, {cmd.error}. Mande `ajuda` para ver os comandos.")
    elif cmd.kind == "now":
        since = _now_ms() - 48 * 3600 * 1000
        lines = []
        for sensor in store.sensors_since(since):
            item = store.latest(sensor)
            if item:
                lines.append(describe_latest(sensor, item, TIMEZONE))
        slack.post_message(channel, "\n".join(lines) if lines else "Nenhuma leitura nas últimas 48h.")
    elif cmd.kind == "chart":
        since = _now_ms() - cmd.hours * 3600 * 1000
        sensors = [cmd.sensor] if cmd.sensor else store.sensors_since(since)
        series = {s: rows for s in sensors if (rows := store.readings(s, since))}
        if not series:
            target = f" para o sensor `{cmd.sensor}`" if cmd.sensor else ""
            slack.post_message(channel, f"Nenhuma leitura nas últimas {cmd.hours}h{target}.")
        else:
            now = datetime.now(TIMEZONE)
            png = render_chart(series, TIMEZONE, cmd.hours, now)
            slack.upload_png(
                channel,
                png,
                filename=f"sensores-{now:%Y%m%d-%H%M}.png",
                title=f"Sensores — últimas {cmd.hours}h",
                comment=summarize(series, TIMEZONE),
            )
    return cmd.kind


def lambda_handler(event: dict, context) -> dict:
    channel = event["channel"]
    slack = _client()
    try:
        kind = handle(event.get("text", ""), channel, _store(), slack)
    except Exception:
        logger.exception("Failed to handle event %s", event.get("event_id"))
        slack.post_message(channel, ":warning: Algo deu errado ao gerar a resposta. Os detalhes estão nos logs.")
        raise
    logger.info("Handled event %s as %s", event.get("event_id"), kind)
    return {"handled": kind}
