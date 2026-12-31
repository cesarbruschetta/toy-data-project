import pytest

from etch.application.accept_message import AcceptMessage
from etch.application.ports import IncomingMessage


class RecordingDispatcher:
    def __init__(self):
        self.dispatched = []

    def dispatch(self, message):
        self.dispatched.append(message)


def message(team="T0TEAM", user="U0OWNER"):
    return IncomingMessage(team=team, user=user, channel="D0DM", text="gráfico 24h", event_id="Ev123")


def test_owner_is_dispatched():
    dispatcher = RecordingDispatcher()
    assert AcceptMessage(dispatcher, "T0TEAM", {"U0OWNER"})(message())
    assert dispatcher.dispatched == [message()]


@pytest.mark.parametrize("stranger", [message(user="U0STRANGER"), message(team="T0OTHER"), message(user=None)])
def test_strangers_are_ignored(stranger):
    dispatcher = RecordingDispatcher()
    assert not AcceptMessage(dispatcher, "T0TEAM", {"U0OWNER"})(stranger)
    assert dispatcher.dispatched == []


@pytest.mark.parametrize("team,users", [("", {"U0OWNER"}), ("T0TEAM", set())])
def test_fails_closed_without_allowlist(team, users):
    dispatcher = RecordingDispatcher()
    assert not AcceptMessage(dispatcher, team, users)(message(team=team))
    assert dispatcher.dispatched == []
