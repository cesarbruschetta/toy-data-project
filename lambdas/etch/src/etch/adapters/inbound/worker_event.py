"""Entrada do worker: o pedido que o receiver envia de forma assíncrona."""

import logging
from collections.abc import Callable

from ...application.answer_request import AnswerRequest
from ...application.ports import Replier

logger = logging.getLogger(__name__)


class WorkerEventHandler:
    def __init__(self, answer: AnswerRequest, replier_for: Callable[[str], Replier]):
        self._answer = answer
        self._replier_for = replier_for  # canal → quem responde nele

    def __call__(self, event: dict) -> dict:
        """Evento: {"channel", "user", "text", "event_id"} (veja worker_lambda.py)."""
        replier = self._replier_for(event["channel"])
        try:
            kind = self._answer(event.get("text", ""), replier)
        except Exception:
            logger.exception("Failed to handle event %s", event.get("event_id"))
            replier.failure()
            raise
        logger.info("Handled event %s as %s", event.get("event_id"), kind)
        return {"handled": kind}
