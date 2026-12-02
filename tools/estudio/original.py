#!/usr/bin/env python3
"""Genera el paquete "original": cada versículo en hebreo (AT) o griego (NT),
palabra por palabra, con transliteración, número Strong extendido, glosa en
inglés (y en español para el NT) y un léxico breve. Datos de STEPBible.org
(Tyndale House), licencia CC BY 4.0.

Uso:
    python original.py salida.sqlite TBESH.txt TBESG.txt TAHOT*.txt TAGNT*.txt

Versificación: se usa la referencia inglesa que STEPBible pone primero
(p. ej. "Gen.31.55(32.1)" se guarda como Génesis 31:55), igual que la KJV y la RV1909.
"""
from __future__ import annotations

import html
import re
import sqlite3
import sys
from pathlib import Path

# Abreviaturas de STEPBible -> códigos USFM
STEP_TO_USFM = {
    "Gen": "GEN", "Exo": "EXO", "Lev": "LEV", "Num": "NUM", "Deu": "DEU", "Jos": "JOS", "Jdg": "JDG", "Rut": "RUT",
    "1Sa": "1SA", "2Sa": "2SA", "1Ki": "1KI", "2Ki": "2KI", "1Ch": "1CH", "2Ch": "2CH", "Ezr": "EZR", "Neh": "NEH",
    "Est": "EST", "Job": "JOB", "Psa": "PSA", "Pro": "PRO", "Ecc": "ECC", "Sng": "SNG", "Isa": "ISA", "Jer": "JER",
    "Lam": "LAM", "Ezk": "EZK", "Dan": "DAN", "Hos": "HOS", "Jol": "JOL", "Amo": "AMO", "Oba": "OBA", "Jon": "JON",
    "Mic": "MIC", "Nam": "NAM", "Hab": "HAB", "Zep": "ZEP", "Hag": "HAG", "Zec": "ZEC", "Mal": "MAL",
    "Mat": "MAT", "Mrk": "MRK", "Luk": "LUK", "Jhn": "JHN", "Act": "ACT", "Rom": "ROM", "1Co": "1CO", "2Co": "2CO",
    "Gal": "GAL", "Eph": "EPH", "Php": "PHP", "Col": "COL", "1Th": "1TH", "2Th": "2TH", "1Ti": "1TI", "2Ti": "2TI",
    "Tit": "TIT", "Phm": "PHM", "Heb": "HEB", "Jas": "JAS", "1Pe": "1PE", "2Pe": "2PE", "1Jn": "1JN", "2Jn": "2JN",
    "3Jn": "3JN", "Jud": "JUD", "Rev": "REV",
}

_REF = re.compile(r"^([1-3][A-Z][a-z]|[A-Z][a-z]{2})\.(\d+)\.(\d+)[^#]*#(\d+)=([^\t]+)$")


def parse_ref(cell: str):
    m = _REF.match(cell.strip())
    if not m or m.group(1) not in STEP_TO_USFM:
        return None
    return STEP_TO_USFM[m.group(1)], int(m.group(2)), int(m.group(3)), int(m.group(4)), m.group(5)


def parse_hebrew_line(cols: list[str]):
    """Devuelve (ref, fila) o None. Sigue el texto Leningrado/Qere, como los traductores."""
    ref = parse_ref(cols[0])
    if not ref or ref[4][:1] not in "LQR":
        return None
    word = cols[1].replace("/", "").replace("\\", "").strip()
    xlit = cols[2].replace("/", "").strip()
    gloss = cols[3].replace("/ ", " ").replace("/", " ").strip()
    m = re.search(r"\{([HG]\d+[A-Za-z]?)\}", cols[4])
    strong = m.group(1) if m else ""
    return ref, (word, xlit, gloss, "", strong, cols[5].strip())


def parse_greek_line(cols: list[str]):
    ref = parse_ref(cols[0])
    if not ref:
        return None
    m = re.match(r"(.*?)\s*\(([^)]*)\)\s*$", cols[1])
    word, xlit = (m.group(1), m.group(2)) if m else (cols[1].strip(), "")
    strong, _, grammar = cols[3].partition("=")
    es = cols[8].strip() if len(cols) > 8 else ""
    return ref, (word.strip(), xlit.strip(), cols[2].strip(), es, strong.strip(), grammar.strip())


def read_tagged(lines, parse_line, greek: bool):
    """Agrupa por versículo. En el NT se prefieren las palabras del texto crítico (N);
    si un versículo no tiene ninguna (p. ej. Hch 8:37), se usan las del Texto Recibido (K)."""
    verses: dict[tuple, list] = {}
    for line in lines:
        cols = line.rstrip("\n").split("\t")
        if len(cols) < 6:
            continue
        parsed = parse_line(cols)
        if not parsed:
            continue
        (book, c, v, pos, kind), row = parsed
        verses.setdefault((book, c, v), []).append((pos, kind, row))
    for key, items in verses.items():
        if greek:
            chosen = [i for i in items if "N" in i[1]] or [i for i in items if "K" in i[1]]
        else:
            chosen = items
        seen = set()
        rows = []
        for pos, _, row in sorted(chosen, key=lambda i: i[0]):
            if pos in seen:
                continue
            seen.add(pos)
            rows.append(row)
        yield key, rows


def clean_meaning(s: str) -> str:
    s = re.sub(r"<br\s*/?>", "\n", s, flags=re.I)
    s = re.sub(r"<[^>]+>", "", s)
    s = html.unescape(s)
    return "\n".join(ln.strip() for ln in s.split("\n") if ln.strip())


def read_lexicon(lines) -> dict[str, tuple]:
    out = {}
    for line in lines:
        cols = line.rstrip("\n").split("\t")
        if len(cols) < 8 or not re.match(r"^[HG]\d+[A-Za-z]?$", cols[0]):
            continue
        dstrong = cols[1].split("=")[0].strip()
        if not re.match(r"^[HG]\d+[A-Za-z]?$", dstrong) or dstrong in out:
            continue
        out[dstrong] = (cols[3].strip(), cols[4].strip(), cols[6].strip(), clean_meaning(cols[7])[:4000])
    return out


SCHEMA = """
CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE words (
    book TEXT NOT NULL, chapter INTEGER NOT NULL, verse INTEGER NOT NULL, pos INTEGER NOT NULL,
    word TEXT NOT NULL, xlit TEXT NOT NULL, gloss TEXT NOT NULL, gloss_es TEXT NOT NULL,
    strong TEXT NOT NULL, grammar TEXT NOT NULL
);
CREATE TABLE lexicon (id TEXT PRIMARY KEY, lemma TEXT, xlit TEXT, gloss TEXT, meaning TEXT);
"""


def build(out: Path, lexicon: dict, tagged) -> int:
    if out.exists():
        out.unlink()
    db = sqlite3.connect(out)
    db.executescript(SCHEMA)
    n = 0
    for (book, c, v), rows in tagged:
        db.executemany("INSERT INTO words VALUES (?,?,?,?,?,?,?,?,?,?)",
                       [(book, c, v, i, *r) for i, r in enumerate(rows)])
        n += 1
    db.execute("CREATE INDEX words_ref ON words(book, chapter, verse)")
    db.executemany("INSERT INTO lexicon VALUES (?,?,?,?,?)", [(k, *e) for k, e in lexicon.items()])
    db.executemany("INSERT INTO meta VALUES (?, ?)", [
        ("kind", "original"),
        ("schema_version", "2"),
        ("source", "STEPBible.org (Tyndale House, Cambridge): TAHOT, TAGNT, TBESH y TBESG"),
        ("license", "CC BY 4.0"),
        ("verses", str(n)),
        ("lexicon", str(len(lexicon))),
    ])
    db.commit()
    db.execute("VACUUM")
    db.close()
    return n


def main(argv: list[str] | None = None) -> int:
    a = argv if argv is not None else sys.argv[1:]
    if len(a) < 4:
        print(__doc__)
        return 2
    out, files = Path(a[0]), [Path(x) for x in a[1:]]

    def lines(p: Path):
        with p.open(encoding="utf-8-sig", errors="replace") as f:
            yield from f

    lexicon = {}
    for p in files:
        if p.name.startswith(("TBESH", "TBESG")):
            lexicon.update(read_lexicon(lines(p)))

    def tagged():
        for p in files:
            if p.name.startswith("TAHOT"):
                yield from read_tagged(lines(p), parse_hebrew_line, greek=False)
            elif p.name.startswith("TAGNT"):
                yield from read_tagged(lines(p), parse_greek_line, greek=True)

    n = build(out, lexicon, tagged())
    print(f"{n} versículos, {len(lexicon)} entradas de léxico -> {out} ({out.stat().st_size / 1048576:.1f} MB)")
    return 0 if n > 30000 else 1


if __name__ == "__main__":
    sys.exit(main())
