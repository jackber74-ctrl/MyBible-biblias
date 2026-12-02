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

OSIS_TO_USFM = {
    "Gen": "GEN", "Exod": "EXO", "Lev": "LEV", "Num": "NUM", "Deut": "DEU", "Josh": "JOS", "Judg": "JDG",
    "Ruth": "RUT", "1Sam": "1SA", "2Sam": "2SA", "1Kgs": "1KI", "2Kgs": "2KI", "1Chr": "1CH", "2Chr": "2CH",
    "Ezra": "EZR", "Neh": "NEH", "Esth": "EST", "Job": "JOB", "Ps": "PSA", "Prov": "PRO", "Eccl": "ECC",
    "Song": "SNG", "Isa": "ISA", "Jer": "JER", "Lam": "LAM", "Ezek": "EZK", "Dan": "DAN", "Hos": "HOS",
    "Joel": "JOL", "Amos": "AMO", "Obad": "OBA", "Jonah": "JON", "Mic": "MIC", "Nah": "NAM", "Hab": "HAB",
    "Zeph": "ZEP", "Hag": "HAG", "Zech": "ZEC", "Mal": "MAL", "Matt": "MAT", "Mark": "MRK", "Luke": "LUK",
    "John": "JHN", "Acts": "ACT", "Rom": "ROM", "1Cor": "1CO", "2Cor": "2CO", "Gal": "GAL", "Eph": "EPH",
    "Phil": "PHP", "Col": "COL", "1Thess": "1TH", "2Thess": "2TH", "1Tim": "1TI", "2Tim": "2TI", "Titus": "TIT",
    "Phlm": "PHM", "Heb": "HEB", "Jas": "JAS", "1Pet": "1PE", "2Pet": "2PE", "1John": "1JN", "2John": "2JN",
    "3John": "3JN", "Jude": "JUD", "Rev": "REV",
}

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
