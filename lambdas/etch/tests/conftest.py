"""Dublês e fixtures comuns dos testes do Etch."""

import importlib
import io
import json
import sys

import pytest


@pytest.fixture(autouse=True)
def fake_aws_credentials(monkeypatch):
    """Garante que nenhum teste alcance uma conta AWS de verdade."""
    monkeypatch.delenv("AWS_PROFILE", raising=False)
    monkeypatch.setenv("AWS_DEFAULT_REGION", "us-east-1")
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "test")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "test")


class _FakeResponse(io.BytesIO):
    status = 200


@pytest.fixture()
def slack_api(monkeypatch):
    """Troca o HTTP do Slack: guarda as requisições e devolve as respostas da fila (ou {"ok": true})."""

    class Api:
        def __init__(self):
            self.requests, self.responses = [], []

        def urlopen(self, request, timeout):
            self.requests.append(request)
            response = self.responses.pop(0) if self.responses else {"ok": True}
            return _FakeResponse(json.dumps(response).encode())

    api = Api()
    monkeypatch.setattr("urllib.request.urlopen", api.urlopen)
    return api


@pytest.fixture()
def load_entrypoint(monkeypatch):
    """Importa um handler do zero, como a Lambda faz ao iniciar um container."""

    def load(name: str):
        module = f"etch.entrypoints.{name}"
        monkeypatch.delitem(sys.modules, module, raising=False)
        return importlib.import_module(module)

    return load
