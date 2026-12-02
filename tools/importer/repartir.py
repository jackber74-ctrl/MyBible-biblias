#!/usr/bin/env python3
"""Reparte los paquetes en varios releases (GitHub admite hasta 1000 archivos por
release) y añade a cada entrada de catalogo.json la URL de descarga.

Uso:
    python repartir.py paquetes/ dueño/repo [--por-release 900]

Escribe paquetes/catalogo.json actualizado y un archivo paquetes/release-<etiqueta>.txt
por release con los archivos que le tocan.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path


def assign(catalog: list[dict], repo: str, per_release: int) -> dict[str, list[str]]:
    groups: dict[str, list[str]] = {}
    for i, meta in enumerate(sorted(catalog, key=lambda m: m["id"])):
        tag = f"biblias-{i // per_release + 1}"
        meta["url"] = f"https://github.com/{repo}/releases/download/{tag}/{meta['file']}"
        groups.setdefault(tag, []).append(meta["file"])
    return groups


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("carpeta", type=Path)
    p.add_argument("repo")
    p.add_argument("--por-release", type=int, default=900)
    a = p.parse_args(argv)
    cat_path = a.carpeta / "catalogo.json"
    catalog = json.loads(cat_path.read_text(encoding="utf-8"))
    groups = assign(catalog, a.repo, a.por_release)
    cat_path.write_text(json.dumps(catalog, ensure_ascii=False, indent=1), encoding="utf-8")
    for tag, files in groups.items():
        (a.carpeta / f"release-{tag}.txt").write_text("\n".join(files) + "\n", encoding="utf-8")
        print(f"{tag}: {len(files)} paquetes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
