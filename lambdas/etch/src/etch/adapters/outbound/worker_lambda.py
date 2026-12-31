"""Entrega o pedido à Lambda worker, sem esperar a resposta."""

import json

from ...application.ports import IncomingMessage


class WorkerLambdaDispatcher:
    def __init__(self, lambda_client, function_name: str):
        self._client = lambda_client
        self._function_name = function_name

    def dispatch(self, message: IncomingMessage) -> None:
        self._client.invoke(
            FunctionName=self._function_name,
            InvocationType="Event",
            Payload=json.dumps({
                "event_id": message.event_id,
                "channel": message.channel,
                "user": message.user,
                "text": message.text,
            }).encode(),
        )
