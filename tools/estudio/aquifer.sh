#!/usr/bin/env bash
# Baja solo la parte en español de los recursos de Bible Aquifer y genera los paquetes.
set -euo pipefail
out="${1:?carpeta de salida}"
here="$(cd "$(dirname "$0")" && pwd)"
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT

bajar() {
  git clone -q --depth 1 --filter=blob:none --sparse "https://github.com/BibleAquifer/$1.git" "$tmp/$1"
  git -C "$tmp/$1" sparse-checkout set spa
}

bajar AquiferOpenStudyNotes
python "$here/aquifer.py" notas "$tmp/AquiferOpenStudyNotes/spa" "$out" --minimo 1000
bajar AquiferOpenBibleDictionary
python "$here/aquifer.py" temas "$tmp/AquiferOpenBibleDictionary/spa" "$out" --minimo 100
