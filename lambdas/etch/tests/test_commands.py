import pytest

from commands import MAX_HOURS, parse


@pytest.mark.parametrize("text", ["ajuda", "Ajuda", "help", "?", "", "  oi ", "<@U0BOT> ajuda"])
def test_help(text):
    assert parse(text).kind == "help"


@pytest.mark.parametrize("text", ["agora", "AGORA", "última leitura", "status"])
def test_now(text):
    assert parse(text).kind == "now"


@pytest.mark.parametrize("text,sensor,hours", [
    ("gráfico", None, 24),
    ("grafico 24h", None, 24),
    ("Gráfico 6h", None, 6),
    ("gráfico buzz", "buzz", 24),
    ("gráfico buzz 12h", "buzz", 12),
    ("gráfico 12h buzz", "buzz", 12),
    ("chart dev_sensor", "dev_sensor", 24),
    ("<@U0BOT> gráfico woody", "woody", 24),
])
def test_chart(text, sensor, hours):
    cmd = parse(text)
    assert (cmd.kind, cmd.sensor, cmd.hours) == ("chart", sensor, hours)


@pytest.mark.parametrize("text", ["gráfico 0h", f"gráfico {MAX_HOURS + 1}h", "gráfico buzz!!"])
def test_invalid_chart(text):
    cmd = parse(text)
    assert cmd.kind == "invalid" and cmd.error


@pytest.mark.parametrize("text", ["qual a temperatura?", "bom dia etch"])
def test_unknown(text):
    assert parse(text).kind == "unknown"
