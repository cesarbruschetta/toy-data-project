"""Caso de uso do receiver: só o dono, no workspace dele, é atendido."""

import logging
from collections.abc import Collection

from .ports import IncomingMessage, RequestDispatcher

logger = logging.getLogger(__name__)


class AcceptMessage:
    def __init__(self, dispatcher: RequestDispatcher, allowed_team: str, allowed_users: Collection[str]):
        self._dispatcher = dispatcher
        self._allowed_team = allowed_team
        self._allowed_users = allowed_users

    def __call__(self, message: IncomingMessage) -> bool:
        """Encaminha a mensagem se ela for permitida. Devolve se foi aceita."""
        if not self._allowed_team or not self._allowed_users:
            logger.warning("Allowlist not configured — ignoring message from user=%s", message.user)
            return False
        if message.team != self._allowed_team or message.user not in self._allowed_users:
            # Logar o ID ajuda a descobrir o Member ID certo na primeira configuração
            logger.warning("Ignored DM from team=%s user=%s", message.team, message.user)
            return False

        self._dispatcher.dispatch(message)
        logger.info("Dispatched event %s to worker", message.event_id)
        return True
