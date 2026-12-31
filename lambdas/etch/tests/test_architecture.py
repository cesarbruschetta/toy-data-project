"""
Protege a regra do hexágono: as dependências apontam sempre para dentro.

O domínio só conhece a si mesmo e a biblioteca padrão; a aplicação, o domínio.
"""

import ast
import subprocess
import sys
from pathlib import Path

import pytest

SRC = Path(__file__).parent.parent / "src"
ALLOWED = {
    "domain": ("etch.domain",),
    "application": ("etch.domain", "etch.application"),
}


def imported_modules(path: Path):
    package = path.relative_to(SRC).parent.parts
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            yield from (alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            base = package[: len(package) - node.level + 1] if node.level else ()
            yield ".".join([*base, *filter(None, [node.module])])


@pytest.mark.parametrize("layer", ALLOWED)
def test_layer_only_depends_inwards(layer):
    files = list((SRC / "etch" / layer).rglob("*.py"))
    assert files
    outside = {
        f"{path.name} → {module}"
        for path in files
        for module in imported_modules(path)
        if module.split(".")[0] not in sys.stdlib_module_names and not module.startswith(ALLOWED[layer])
    }
    assert outside == set()


def test_receiver_starts_without_the_layer():
    """O receiver não tem a Lambda Layer: não pode precisar do matplotlib nem das dependências dele."""
    code = (
        "import sys; sys.modules.update(matplotlib=None, numpy=None, PIL=None, tzdata=None);"
        "import etch.entrypoints.receiver"
    )
    env = {
        "PYTHONPATH": str(SRC),
        "AWS_DEFAULT_REGION": "us-east-1",
        "SLACK_SIGNING_SECRET_PARAM": "/test/secret",
        "WORKER_FUNCTION_NAME": "worker",
    }
    result = subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
