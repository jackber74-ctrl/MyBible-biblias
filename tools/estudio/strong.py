#!/usr/bin/env python3
"""Genera el paquete "original": cada versículo de la KJV (dominio público,
módulo SWORD de CrossWire con números Strong) dividido en palabras con su
número Strong, más los diccionarios hebreo y griego de Strong (1890, en la
versión JSON de Open Scriptures, CC BY-SA).

Uso:
    python strong.py KJV.zip strongs-hebrew-dictionary.js strongs-greek-dictionary.js original.sqlite
"""
from __future__ import annotations

import html
import json
import re
import sqlite3
import sys
import tempfile
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import comentarios  # noqa: E402
from libros import OSIS_TO_USFM  # noqa: E402

_DROP = re.compile(r"<(note|title)\b[^>]*>.*?</\1>", re.I | re.S)
_W = re.compile(r"<w\b([^>]*)>(.*?)</w>", re.S)
_TAG = re.compile(r"<[^>]+>")
_LEMMA = re.compile(r'lemma="([^"]*)"')
_NUM = re.compile(r"strong:([HG])0*(\d+)")


def strongs_of(attrs: str) -> list[str]:
    m = _LEMMA.search(attrs)
    return [f"{p}{n}" for p, n in _NUM.findall(m.group(1))] if m else []


def _plain(s: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(_TAG.sub("", s)))


def split_words(markup: str) -> list[tuple[str, str]]:
    """Divide un versículo OSIS en (texto, números Strong separados por espacio).
    El texto sin etiqueta Strong queda con número vacío."""
    s = _DROP.sub("", markup)
    out: list[tuple[str, str]] = []
    pos = 0
    for m in _W.finditer(s):
        before = _plain(s[pos:m.start()])
        if before.strip():
            out.append((before.strip(), ""))
        word = _plain(m.group(2)).strip()
        nums = strongs_of(m.group(1))
        if word or nums:
            out.append((word, " ".join(nums)))
        pos = m.end()
    tail = _plain(s[pos:])
    if tail.strip():
        out.append((tail.strip(), ""))
    return out


def load_dictionary(js_text: str) -> dict:
    start = js_text.index("{", js_text.index("="))
    end = js_text.rindex("}") + 1
    return json.loads(js_text[start:end])


SCHEMA = """
CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE words (
    book TEXT NOT NULL, chapter INTEGER NOT NULL, verse INTEGER NOT NULL,
    pos INTEGER NOT NULL, word TEXT NOT NULL, strongs TEXT NOT NULL
);
CREATE TABLE lexicon (
    id TEXT PRIMARY KEY, lemma TEXT, xlit TEXT, pron TEXT,
    derivation TEXT, definition TEXT, kjv_def TEXT
);
"""


def write_package(out: Path, verses, lexicon: dict) -> int:
    """verses: iterable de (book, chapter, verse, markup)."""
    if out.exists():
        out.unlink()
    db = sqlite3.connect(out)
    db.executescript(SCHEMA)
    count = 0
    for book, c, v, markup in verses:
        rows = [(book, c, v, i, w, n) for i, (w, n) in enumerate(split_words(markup))]
        db.executemany("INSERT INTO words VALUES (?,?,?,?,?,?)", rows)
        count += bool(rows)
    db.execute("CREATE INDEX words_ref ON words(book, chapter, verse)")
    db.executemany(
        "INSERT INTO lexicon VALUES (?,?,?,?,?,?,?)",
        [
            (k, e.get("lemma"), e.get("xlit") or e.get("translit"), e.get("pron"), e.get("derivation"),
             e.get("strongs_def"), e.get("kjv_def"))
            for k, e in lexicon.items()
        ],
    )
    db.executemany("INSERT INTO meta VALUES (?, ?)", [
        ("kind", "original"),
        ("schema_version", "1"),
        ("source", "King James Version con números Strong (CrossWire, dominio público); "
                   "diccionarios de Strong de Open Scriptures (CC BY-SA)"),
        ("verses", str(count)),
        ("lexicon", str(len(lexicon))),
    ])
    db.commit()
    db.execute("VACUUM")
    db.close()
    return count


def kjv_verses(module_dir: Path, conf: dict):
    from pysword.bible import SwordBible

    bible = SwordBible(
        str(module_dir / conf["datapath"].lstrip("./")),
        conf["moddrv"].lower(),
        conf.get("versification", "KJV").lower(),
        conf.get("encoding", "").lower() or None,
        conf.get("sourcetype") or None,
        conf.get("blocktype", "BOOK").upper(),
        conf.get("compresstype", "ZIP").upper(),
        None,
    )
    for books in bible.get_structure().get_books().values():
        for book in books:
            code = OSIS_TO_USFM.get(book.osis_name)
            if not code:
                continue
            for c, n in enumerate(book.chapter_lengths, start=1):
                for v in range(1, n + 1):
                    yield code, c, v, bible.get(books=[book.name], chapters=[c], verses=[v], clean=False)


def main(argv: list[str] | None = None) -> int:
    a = argv if argv is not None else sys.argv[1:]
    if len(a) != 4:
        print(__doc__)
        return 2
    kjv_zip, heb, grk, out = map(Path, a)
    lexicon = {**load_dictionary(heb.read_text("utf-8")), **load_dictionary(grk.read_text("utf-8"))}
    with tempfile.TemporaryDirectory() as tmp:
        zipfile.ZipFile(kjv_zip).extractall(tmp)
        conf = comentarios.parse_conf(next(Path(tmp, "mods.d").glob("*.conf")).read_text("utf-8", "replace"))
        lic = conf.get("distributionlicense", "")
        print(f"Licencia del módulo {conf['_id']}: {lic}")
        if not (comentarios.is_public_domain(conf) or "for any purpose" in lic.lower()):
            print("La licencia del módulo no permite redistribuirlo")
            return 1
        n = write_package(out, kjv_verses(Path(tmp), conf), lexicon)
    print(f"{n} versículos, {len(lexicon)} entradas de diccionario -> {out} ({out.stat().st_size / 1048576:.1f} MB)")
    return 0 if n > 30000 else 1


if __name__ == "__main__":
    sys.exit(main())
