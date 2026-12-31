"""
Protege a regra do hexágono: as dependências apontam sempre para dentro.

O domínio só conhece a si mesmo e a biblioteca padrão; a aplicação, o domínio.
"""

import ast
import sys
from pathlib import Path

import pytest

SRC = Path(__file__).parent.parent / "src"
ALLOWED = {
    "domain": ("lenny.domain",),
    "application": ("lenny.domain", "lenny.application"),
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
    files = list((SRC / "lenny" / layer).rglob("*.py"))
    assert files
    outside = {
        f"{path.name} → {module}"
        for path in files
        for module in imported_modules(path)
        if module.split(".")[0] not in sys.stdlib_module_names and not module.startswith(ALLOWED[layer])
    }
    assert outside == set()
