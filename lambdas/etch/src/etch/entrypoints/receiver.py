"""Lambda etch-receiver: endpoint público dos eventos do Slack."""

import logging
import os

import boto3

from ..adapters.inbound.slack_webhook import SlackWebhook
from ..adapters.outbound.ssm_secret import SsmSecret
from ..adapters.outbound.worker_lambda import WorkerLambdaDispatcher
from ..application.accept_message import AcceptMessage
from ..settings import ReceiverSettings

logging.getLogger().setLevel(logging.INFO)

_settings = ReceiverSettings.from_env(os.environ)
_webhook = SlackWebhook(
    signing_secret=SsmSecret(boto3.client("ssm"), _settings.signing_secret_param),
    accept=AcceptMessage(
        WorkerLambdaDispatcher(boto3.client("lambda"), _settings.worker_function_name),
        _settings.allowed_team_id,
        _settings.allowed_user_ids,
    ),
)


def lambda_handler(event: dict, context) -> dict:
    return _webhook(event)
