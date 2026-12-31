import json
import urllib.parse

import pytest

from etch.adapters.outbound.slack_client import SlackClient, SlackError


@pytest.fixture()
def client():
    return SlackClient(lambda: "xoxb-test")


def test_post_message_sends_bearer_token(client, slack_api):
    client.post_message("D123", "oi")
    [request] = slack_api.requests
    assert request.full_url == "https://slack.com/api/chat.postMessage"
    assert request.get_header("Authorization") == "Bearer xoxb-test"
    assert urllib.parse.parse_qs(request.data.decode())["channel"] == ["D123"]


def test_api_error_raises(client, slack_api):
    slack_api.responses = [{"ok": False, "error": "channel_not_found"}]
    with pytest.raises(SlackError, match="channel_not_found"):
        client.post_message("D123", "oi")


def test_upload_png_uses_three_step_flow(client, slack_api):
    slack_api.responses = [
        {"ok": True, "upload_url": "https://files.slack.com/upload/v1/abc", "file_id": "F1"},
        {},  # resposta do upload (corpo ignorado)
        {"ok": True},
    ]
    client.upload_png("D123", b"\x89PNG", "g.png", "Título", "resumo")

    ticket, upload, complete = slack_api.requests
    assert ticket.full_url == "https://slack.com/api/files.getUploadURLExternal"
    assert upload.full_url == "https://files.slack.com/upload/v1/abc"
    assert complete.full_url == "https://slack.com/api/files.completeUploadExternal"
    assert urllib.parse.parse_qs(ticket.data.decode())["length"] == ["4"]
    assert upload.data == b"\x89PNG"
    # O token só vai para a API do Slack, nunca para a URL de upload
    assert upload.get_header("Authorization") is None
    done = urllib.parse.parse_qs(complete.data.decode())
    assert json.loads(done["files"][0]) == [{"id": "F1", "title": "Título"}]
    assert done["channel_id"] == ["D123"]
