from zoneinfo import ZoneInfo

import pytest

from etch.settings import ReceiverSettings, SettingsError, WorkerSettings

RECEIVER = {"SLACK_SIGNING_SECRET_PARAM": "/p/secret", "WORKER_FUNCTION_NAME": "worker"}
WORKER = {"HOT_TABLE_NAME": "hot", "SLACK_BOT_TOKEN_PARAM": "/p/token"}


def test_receiver_reads_allowlist():
    settings = ReceiverSettings.from_env({**RECEIVER, "ALLOWED_TEAM_ID": "T1", "ALLOWED_USER_IDS": "U1, U2,"})
    assert settings == ReceiverSettings("/p/secret", "worker", "T1", frozenset({"U1", "U2"}))


@pytest.mark.parametrize("env", [{}, {"ALLOWED_TEAM_ID": "", "ALLOWED_USER_IDS": ""}])
def test_receiver_allowlist_is_empty_when_not_configured(env):
    settings = ReceiverSettings.from_env({**RECEIVER, **env})
    assert settings.allowed_team_id == "" and settings.allowed_user_ids == frozenset()


def test_worker_timezone_has_default():
    assert WorkerSettings.from_env(WORKER).timezone == ZoneInfo("America/Sao_Paulo")
    assert WorkerSettings.from_env({**WORKER, "DISPLAY_TIMEZONE": "UTC"}).timezone == ZoneInfo("UTC")


@pytest.mark.parametrize("settings", [ReceiverSettings, WorkerSettings])
def test_missing_variables_are_all_named(settings):
    expected = RECEIVER if settings is ReceiverSettings else WORKER
    with pytest.raises(SettingsError) as error:
        settings.from_env({})
    assert all(name in str(error.value) for name in expected)
