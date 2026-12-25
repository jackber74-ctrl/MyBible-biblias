#!/usr/bin/env bash
# Baja las personas y los lugares de ACAI (Bible Aquifer) y genera atlas.sqlite.
set -euo pipefail
out="${1:?carpeta de salida}"
here="$(cd "$(dirname "$0")" && pwd)"
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT

bajar() {
  git clone -q --depth 1 --filter=blob:none --sparse "https://github.com/BibleAquifer/$1.git" "$tmp/$1"
  git -C "$tmp/$1" sparse-checkout set "${@:2}"
}

bajar ACAI people/json places/json
bajar AquiferOpenBibleDictionary spa
base="https://raw.githubusercontent.com/STEPBible/STEPBible-Data/master/Translators%20Amalgamated%20OT%2BNT"
for p in Gen-Deu Jos-Est Job-Sng Isa-Mal; do
  curl -sSfL --retry 5 --retry-delay 5 -o "$tmp/TAHOT $p.txt" "$base/TAHOT%20$p%20-%20Translators%20Amalgamated%20Hebrew%20OT%20-%20STEPBible.org%20CC%20BY.txt"
done
python "$here/atlas.py" "$tmp/ACAI" "$tmp/AquiferOpenBibleDictionary/spa" "$out" "$tmp"/TAHOT*.txt
