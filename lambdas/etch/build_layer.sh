#!/usr/bin/env bash
# Monta a Lambda Layer do worker do Etch (matplotlib + tzdata) para arm64/Python 3.12.
# As versões vêm travadas do poetry.lock (grupo "layer"). Usa só wheels binárias do
# PyPI (--platform), então não precisa de Docker.
# Saída: lambdas/etch/dist/etch-layer.zip (lida pelo Terraform em infra/modules/chatops).
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
BUILD="$HERE/build/layer"
OUT="$HERE/dist/etch-layer.zip"

cd "$HERE"
rm -rf "$BUILD"
mkdir -p "$BUILD/python" "$HERE/dist"

poetry install --quiet
poetry export --only layer --output "$BUILD/requirements.txt"

poetry run python -m pip install --quiet --disable-pip-version-check \
  --platform manylinux2014_aarch64 --implementation cp --python-version 3.12 \
  --only-binary=:all: --require-hashes --target "$BUILD/python" \
  -r "$BUILD/requirements.txt"

# Remove o que não é usado em runtime (testes, caches, scripts de linha de comando)
find "$BUILD/python" -type d \( -name tests -o -name __pycache__ \) -prune -exec rm -rf {} +
rm -rf "$BUILD/python/bin"

rm -f "$OUT"
poetry run python - "$BUILD" "$OUT" <<'PY'
import os, sys, zipfile
root, out = sys.argv[1], sys.argv[2]
with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
    for d, _, files in sorted(os.walk(os.path.join(root, "python"))):
        for f in sorted(files):
            p = os.path.join(d, f)
            info = zipfile.ZipInfo.from_file(p, os.path.relpath(p, root))
            info.date_time = (2024, 1, 1, 0, 0, 0)  # zip reprodutível → hash estável no Terraform
            with open(p, "rb") as fh:
                z.writestr(info, fh.read(), zipfile.ZIP_DEFLATED)
print(f"{out}: {os.path.getsize(out) / 1e6:.1f} MB")
PY
