"""
Cliente mínimo da Web API do Slack.

Usa só a biblioteca padrão (urllib) — nada de SDK extra no pacote da Lambda.
Upload: https://api.slack.com/messaging/files#uploading_files
"""

import json
import urllib.parse
import urllib.request
from collections.abc import Callable

SLACK_API = "https://slack.com/api/"


class SlackError(RuntimeError):
    def __init__(self, method: str, error: str | None):
        super().__init__(f"Slack API {method} failed: {error}")
        self.method = method
        self.error = error


class SlackClient:
    def __init__(self, bot_token: Callable[[], str], timeout: int = 10):
        self._token = bot_token
        self._timeout = timeout

    def _call(self, method: str, params: dict) -> dict:
        data = urllib.parse.urlencode(params).encode()
        req = urllib.request.Request(
            SLACK_API + method,
            data=data,
            headers={
                "Authorization": f"Bearer {self._token()}",
                "Content-Type": "application/x-www-form-urlencoded; charset=utf-8",
            },
        )
        with urllib.request.urlopen(req, timeout=self._timeout) as resp:  # noqa: S310 (URL fixa https)
            payload = json.load(resp)
        if not payload.get("ok"):
            raise SlackError(method, payload.get("error"))
        return payload

    def post_message(self, channel: str, text: str) -> dict:
        return self._call("chat.postMessage", {"channel": channel, "text": text, "mrkdwn": "true"})

    def upload_png(self, channel: str, png: bytes, filename: str, title: str, comment: str) -> None:
        """Fluxo atual de upload do Slack: pede URL → envia bytes → finaliza no canal."""
        ticket = self._call("files.getUploadURLExternal", {"filename": filename, "length": str(len(png))})
        req = urllib.request.Request(
            ticket["upload_url"], data=png, headers={"Content-Type": "application/octet-stream"}
        )
        with urllib.request.urlopen(req, timeout=self._timeout) as resp:  # noqa: S310
            if resp.status != 200:
                raise SlackError("upload", f"HTTP {resp.status}")
        self._call(
            "files.completeUploadExternal",
            {
                "files": json.dumps([{"id": ticket["file_id"], "title": title}]),
                "channel_id": channel,
                "initial_comment": comment,
            },
        )
