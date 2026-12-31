"""
Configuração das duas Lambdas, lida das variáveis de ambiente (definidas no Terraform).

Dataclasses, e não pydantic, de propósito: o receiver precisa iniciar rápido (o Slack
espera no máximo 3s) e não tem Lambda Layer para carregar dependências.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from zoneinfo import ZoneInfo


class SettingsError(ValueError):
    pass


def _required(env: Mapping[str, str], *names: str) -> list[str]:
    missing = [name for name in names if not env.get(name)]
    if missing:
        raise SettingsError(f"variáveis de ambiente ausentes: {', '.join(missing)}")
    return [env[name] for name in names]


@dataclass(frozen=True)
class ReceiverSettings:
    signing_secret_param: str
    worker_function_name: str
    # Vazios = ninguém é atendido (o bot fica fechado)
    allowed_team_id: str
    allowed_user_ids: frozenset[str]

    @classmethod
    def from_env(cls, env: Mapping[str, str]) -> "ReceiverSettings":
        secret_param, worker = _required(env, "SLACK_SIGNING_SECRET_PARAM", "WORKER_FUNCTION_NAME")
        users = (user.strip() for user in env.get("ALLOWED_USER_IDS", "").split(","))
        return cls(secret_param, worker, env.get("ALLOWED_TEAM_ID", ""), frozenset(filter(None, users)))


@dataclass(frozen=True)
class WorkerSettings:
    hot_table_name: str
    bot_token_param: str
    timezone: ZoneInfo

    @classmethod
    def from_env(cls, env: Mapping[str, str]) -> "WorkerSettings":
        table, token_param = _required(env, "HOT_TABLE_NAME", "SLACK_BOT_TOKEN_PARAM")
        return cls(table, token_param, ZoneInfo(env.get("DISPLAY_TIMEZONE", "America/Sao_Paulo")))
