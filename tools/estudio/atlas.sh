#!/usr/bin/env bash
# Baja solo las personas y los lugares de ACAI (Bible Aquifer) para el atlas.
set -euo pipefail
out="${1:?carpeta de salida}"
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
git clone -q --depth 1 --filter=blob:none --sparse "https://github.com/BibleAquifer/ACAI.git" "$tmp/ACAI"
git -C "$tmp/ACAI" sparse-checkout set people places
cd "$tmp/ACAI"
git ls-tree -d -r --name-only HEAD | head -60
cat people/README.md places/README.md
for n in Abraham Aaron Bethel Corinth; do find people places -name "$n.json" -exec sh -c 'echo "## $1"; head -c 9000 "$1"' _ {} \; ; done
