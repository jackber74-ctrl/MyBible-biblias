#!/usr/bin/env python3
"""Convierte las referencias cruzadas de OpenBible.info (CC BY) en un paquete
SQLite que la app descarga una sola vez y consulta sin internet.

Uso:
    python referencias.py cross_references.txt referencias.sqlite

El archivo de entrada tiene columnas separadas por tabuladores:
    From Verse   To Verse                    Votes
    Gen.1.1      Prov.8.22-Prov.8.30         59

Solo se guardan las referencias con votos positivos. Los libros pasan de
abreviaturas OSIS a los códigos USFM que usan los paquetes de Biblias.
"""
from __future__ import annotations

import argparse
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from libros import OSIS_TO_USFM  # noqa: E402

SCHEMA = """
CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE xref (
    book TEXT NOT NULL, chapter INTEGER NOT NULL, verse INTEGER NOT NULL,
    to_book TEXT NOT NULL, to_chapter INTEGER NOT NULL, to_verse INTEGER NOT NULL,
    end_chapter INTEGER NOT NULL, end_verse INTEGER NOT NULL,
    votes INTEGER NOT NULL
);
"""


def parse_ref(ref: str) -> tuple[str, int, int]:
    book, chapter, verse = ref.split(".")
    return OSIS_TO_USFM[book], int(chapter), int(verse)


def parse_line(line: str) -> tuple | None:
    parts = line.rstrip("\n").split("\t")
    if len(parts) < 3 or parts[0].startswith("From"):
        return None
    try:
        votes = int(parts[2])
        if votes <= 0:
            return None
        b, c, v = parse_ref(parts[0])
        start, _, end = parts[1].partition("-")
        tb, tc, tv = parse_ref(start)
        if end:
            eb, ec, ev = parse_ref(end)
            if eb != tb:  # un rango entre libros se reduce a su inicio
                ec, ev = tc, tv
        else:
            ec, ev = tc, tv
    except (KeyError, ValueError):
        return None
    return b, c, v, tb, tc, tv, ec, ev, votes


def build(lines, out: Path) -> int:
    if out.exists():
        out.unlink()
    db = sqlite3.connect(out)
    db.executescript(SCHEMA)
    rows = [r for r in map(parse_line, lines) if r]
    rows.sort(key=lambda r: (r[0], r[1], r[2], -r[8]))
    db.executemany("INSERT INTO xref VALUES (?,?,?,?,?,?,?,?,?)", rows)
    db.execute("CREATE INDEX xref_from ON xref(book, chapter, verse)")
    db.executemany("INSERT INTO meta VALUES (?, ?)", [
        ("kind", "referencias"),
        ("schema_version", "1"),
        ("source", "OpenBible.info cross references"),
        ("license", "CC BY 4.0"),
        ("license_url", "https://www.openbible.info/labs/cross-references/"),
        ("count", str(len(rows))),
    ])
    db.commit()
    db.execute("VACUUM")
    db.close()
    return len(rows)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("entrada", type=Path)
    p.add_argument("salida", type=Path)
    a = p.parse_args(argv)
    with a.entrada.open(encoding="utf-8-sig") as f:
        n = build(f, a.salida)
    print(f"{n} referencias -> {a.salida} ({a.salida.stat().st_size / 1048576:.1f} MB)")
    return 0 if n else 1


if __name__ == "__main__":
    sys.exit(main())
