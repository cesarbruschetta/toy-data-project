import pytest

from etch.adapters.outbound.rules_interpreter import RulesInterpreter
from etch.domain.command import MAX_HOURS

interpret = RulesInterpreter().interpret


@pytest.mark.parametrize("text", ["ajuda", "Ajuda", "help", "?", "", "  oi ", "<@U0BOT> ajuda"])
def test_help(text):
    assert interpret(text).kind == "help"


@pytest.mark.parametrize("text", ["agora", "AGORA", "última leitura", "status"])
def test_now(text):
    assert interpret(text).kind == "now"


@pytest.mark.parametrize("text,sensor,hours", [
    ("gráfico", None, 24),
    ("grafico 24h", None, 24),
    ("Gráfico 6h", None, 6),
    ("gráfico buzz", "buzz", 24),
    ("gráfico buzz 12h", "buzz", 12),
    ("gráfico 12h buzz", "buzz", 12),
    ("gráfico quarto-bebe-mijia", "quarto-bebe-mijia", 24),
    ("chart dev_sensor", "dev_sensor", 24),
    ("<@U0BOT> gráfico woody", "woody", 24),
])
def test_chart(text, sensor, hours):
    command = interpret(text)
    assert (command.kind, command.sensor, command.hours) == ("chart", sensor, hours)


@pytest.mark.parametrize("text", ["gráfico 0h", f"gráfico {MAX_HOURS + 1}h", "gráfico buzz!!"])
def test_invalid_chart(text):
    command = interpret(text)
    assert command.kind == "invalid" and command.error


@pytest.mark.parametrize("text", ["qual a temperatura?", "bom dia etch"])
def test_unknown(text):
    assert interpret(text).kind == "unknown"
