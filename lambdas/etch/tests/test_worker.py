import importlib

import pytest


class FakeSlack:
    def __init__(self):
        self.messages, self.uploads = [], []

    def post_message(self, channel, text):
        self.messages.append((channel, text))

    def upload_png(self, channel, png, filename, title, comment):
        self.uploads.append({"channel": channel, "png": png, "filename": filename, "title": title,
                             "comment": comment})


class FakeStore:
    def __init__(self, data):
        self.data = data  # sensor -> rows

    def sensors_since(self, since_ms):
        return sorted(s for s, rows in self.data.items() if any(r["ts"] >= since_ms for r in rows))

    def readings(self, sensor, since_ms):
        return [r for r in self.data.get(sensor, []) if r["ts"] >= since_ms]

    def latest(self, sensor):
        rows = self.data.get(sensor)
        return rows[-1] if rows else None


NOW = 1_700_000_000_000


@pytest.fixture()
def worker(monkeypatch):
    import worker as mod
    importlib.reload(mod)
    monkeypatch.setattr(mod, "_now_ms", lambda: NOW)
    return mod


def _rows(n=3):
    return [{"ts": NOW - (n - i) * 60_000, "temperature": 20 + i, "humidity": 50} for i in range(n)]


def test_help(worker):
    slack = FakeSlack()
    assert worker.handle("ajuda", "D1", FakeStore({}), slack) == "help"
    assert "gráfico" in slack.messages[0][1]


def test_unknown_includes_help(worker):
    slack = FakeSlack()
    worker.handle("qual a cor do céu", "D1", FakeStore({}), slack)
    assert slack.messages[0][1].startswith("Não entendi")


def test_chart_uploads_png_with_summary(worker, monkeypatch):
    monkeypatch.setattr(worker, "render_chart", lambda series, tz, hours, now: b"\x89PNG-fake")
    slack = FakeSlack()
    worker.handle("gráfico 24h", "D1", FakeStore({"buzz": _rows(), "woody": _rows()}), slack)
    [upload] = slack.uploads
    assert upload["channel"] == "D1" and upload["png"] == b"\x89PNG-fake"
    assert "*buzz*" in upload["comment"] and "*woody*" in upload["comment"]
    assert upload["title"] == "Sensores — últimas 24h"


def test_chart_single_sensor(worker, monkeypatch):
    captured = {}
    monkeypatch.setattr(worker, "render_chart", lambda series, tz, hours, now: captured.update(series) or b"png")
    worker.handle("gráfico buzz 6h", "D1", FakeStore({"buzz": _rows(), "woody": _rows()}), FakeSlack())
    assert list(captured) == ["buzz"]


def test_chart_without_data(worker):
    slack = FakeSlack()
    worker.handle("gráfico buzz", "D1", FakeStore({}), slack)
    assert slack.messages == [("D1", "Nenhuma leitura nas últimas 24h para o sensor `buzz`.")]
    assert slack.uploads == []


def test_now_lists_latest_per_sensor(worker):
    slack = FakeSlack()
    worker.handle("agora", "D1", FakeStore({"buzz": _rows(), "woody": _rows()}), slack)
    text = slack.messages[0][1]
    assert text.count("\n") == 1 and "*buzz*" in text and "*woody*" in text


def test_handler_reports_error_to_user(worker, monkeypatch):
    slack = FakeSlack()
    monkeypatch.setattr(worker, "_client", lambda: slack)

    class Boom:
        def sensors_since(self, *_):
            raise RuntimeError("dynamo down")

    monkeypatch.setattr(worker, "_store", lambda: Boom())
    with pytest.raises(RuntimeError):
        worker.lambda_handler({"channel": "D1", "text": "gráfico"}, None)
    assert slack.messages[-1][1].startswith(":warning:")
