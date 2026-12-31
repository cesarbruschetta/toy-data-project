"""Lambda etch-worker: executa o pedido e responde na DM do Slack."""

import logging
import os

import boto3

from ..adapters.inbound.worker_event import WorkerEventHandler
from ..adapters.outbound.hot_table import HotTableRepository
from ..adapters.outbound.matplotlib_chart import MatplotlibChartRenderer
from ..adapters.outbound.rules_interpreter import RulesInterpreter
from ..adapters.outbound.slack_client import SlackClient
from ..adapters.outbound.slack_replier import SlackReplier
from ..adapters.outbound.ssm_secret import SsmSecret
from ..application.answer_request import AnswerRequest
from ..settings import WorkerSettings

logging.getLogger().setLevel(logging.INFO)

_settings = WorkerSettings.from_env(os.environ)
_slack = SlackClient(SsmSecret(boto3.client("ssm"), _settings.bot_token_param))
_handler = WorkerEventHandler(
    answer=AnswerRequest(
        RulesInterpreter(),
        HotTableRepository(boto3.resource("dynamodb").Table(_settings.hot_table_name)),
        MatplotlibChartRenderer(_settings.timezone),
    ),
    replier_for=lambda channel: SlackReplier(_slack, channel, _settings.timezone),
)


def lambda_handler(event: dict, context) -> dict:
    return _handler(event)
