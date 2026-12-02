#!/usr/bin/env python3
"""Convierte comentarios bíblicos de dominio público de CrossWire (módulos SWORD
zCom o RawCom) en paquetes SQLite que la app descarga y consulta sin internet.

Uso:
    python comentarios.py modulo.zip salida/          # convierte un módulo
    python comentarios.py --listar mods.d.tar.gz      # lista los comentarios del repositorio

Solo convierte módulos cuya licencia (DistributionLicense) dice "Public Domain".
"""
from __future__ import annotations

import argparse
import html
import io
import json
import os
import re
import sqlite3
import sys
import tarfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from libros import OSIS_TO_USFM  # noqa: E402

# zCom y RawCom usan el mismo formato de archivo que zText y RawText.
DRIVERS = {"zcom": "ztext", "zcom4": "ztext4", "rawcom": "rawtext", "rawcom4": "rawtext4"}

ISO_TO_APP = {"en": "en", "es": "es", "pt": "pt", "fr": "fr", "de": "de", "zh": "zh", "ar": "ar", "hi": "hi", "ru": "ru"}


def parse_conf(text: str) -> dict:
    conf, key = {}, ""
    for line in text.splitlines():
        if line.startswith("#") or (line.startswith("[") and line.strip().endswith("]")):
            if line.startswith("["):
                conf["_id"] = line.strip()[1:-1]
            continue
        k, sep, v = line.partition("=")
        if sep and not line.startswith((" ", "\t")):
            key = k.strip().lower()
            conf[key] = v.strip() if key not in conf else conf[key] + "\n" + v.strip()
        elif key and line.strip():
            conf[key] += "\n" + line.strip()
    return conf


def is_public_domain(conf: dict) -> bool:
    return "public domain" in conf.get("distributionlicense", "").lower()


def is_commentary(conf: dict) -> bool:
    return conf.get("moddrv", "").lower() in DRIVERS


_BREAK = re.compile(r"<\s*(br|lb|/p|p|/div|div|/l|l|/item|item)\b[^>]*>", re.I)
_NOTE = re.compile(r"<note\b[^>]*>.*?</note>", re.I | re.S)
_TAG = re.compile(r"<[^>]+>")


def to_text(markup: str) -> str:
    """Quita el marcado (OSIS, ThML o GBF) y deja párrafos separados por líneas en blanco."""
    s = _NOTE.sub("", markup)
    s = _BREAK.sub("\n", s)
    s = re.sub(r"<[A-Z][A-Za-z]{1,3}>", "", s)  # marcas GBF como <FI><Fi>
    s = _TAG.sub("", s)
    s = html.unescape(s)
    lines = [re.sub(r"\s+", " ", ln).strip() for ln in s.split("\n")]
    out, blank = [], False
    for ln in lines:
        if ln:
            if blank and out:
                out.append("")
            out.append(ln)
            blank = False
        else:
            blank = True
    return "\n".join(out).strip()


def group_entries(verses) -> list[tuple[int, int, str]]:
    """Une versículos seguidos con el mismo texto (entradas enlazadas) en un solo rango.
    `verses` es una lista de (versículo, texto)."""
    out: list[list] = []
    for v, text in verses:
        if not text:
            continue
        if out and out[-1][2] == text and out[-1][1] == v - 1:
            out[-1][1] = v
        else:
            out.append([v, v, text])
    return [tuple(e) for e in out]


SCHEMA = """
CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE entries (
    book TEXT NOT NULL, chapter INTEGER NOT NULL,
    verse_start INTEGER NOT NULL, verse_end INTEGER NOT NULL, text TEXT NOT NULL
);
"""


def open_module(module_dir: Path, conf: dict):
    from pysword.bible import SwordBible

    path = module_dir / conf["datapath"].lstrip("./")
    return SwordBible(
        str(path),
        DRIVERS[conf["moddrv"].lower()],
        conf.get("versification", "KJV").lower(),
        conf.get("encoding", "").lower() or None,
        conf.get("sourcetype") or None,
        conf.get("blocktype", "BOOK").upper(),
        conf.get("compresstype", "ZIP").upper(),
        None,
    )


def convert(module_dir: Path, conf: dict, out: Path) -> dict:
    bible = open_module(module_dir, conf)
    rows, errors = [], []
    for testament_books in bible.get_structure().get_books().values():
        for book in testament_books:
            code = OSIS_TO_USFM.get(book.osis_name)
            if not code:
                continue
            for c, n in enumerate(book.chapter_lengths, start=1):
                verses = []
                for v in range(1, n + 1):
                    try:
                        raw = bible.get(books=[book.name], chapters=[c], verses=[v], clean=False)
                    except Exception as e:  # se cuenta y se informa al final
                        errors.append(f"{book.osis_name} {c}:{v}: {e}")
                        raw = ""
                    verses.append((v, to_text(raw) if raw else ""))
                rows += [(code, c, a, b, t) for a, b, t in group_entries(verses)]
    if errors:
        print(f"{len(errors)} versículos con error en {conf['_id']}, por ejemplo: {errors[:3]}")
    if out.exists():
        out.unlink()
    db = sqlite3.connect(out)
    db.executescript(SCHEMA)
    db.executemany("INSERT INTO entries VALUES (?,?,?,?,?)", rows)
    db.execute("CREATE INDEX entries_ref ON entries(book, chapter, verse_start)")
    lang = conf.get("lang", "en").split("-")[0]
    meta = {
        "kind": "comentario",
        "id": conf["_id"],
        "name": conf.get("description", conf["_id"]),
        "language": ISO_TO_APP.get(lang, lang),
        "license": "Dominio público",
        "source": "CrossWire Bible Society (módulo SWORD %s)" % conf["_id"],
        "about": to_text(conf.get("about", "").replace("\\par", "\n"))[:2000],
        "entries": str(len(rows)),
        "schema_version": "1",
    }
    db.executemany("INSERT INTO meta VALUES (?, ?)", list(meta.items()))
    db.commit()
    db.execute("VACUUM")
    db.close()
    meta.update(file=out.name, size=out.stat().st_size)
    return meta


def list_repository(tar_path: Path) -> list[dict]:
    found = []
    with tarfile.open(tar_path) as tar:
        for m in tar.getmembers():
            if not m.name.endswith(".conf"):
                continue
            conf = parse_conf(tar.extractfile(m).read().decode("utf-8", "replace"))
            if is_commentary(conf):
                found.append(conf)
    return found


def write_catalog(folder: Path) -> list[dict]:
    items = []
    for f in sorted(folder.glob("comentario-*.sqlite")):
        db = sqlite3.connect(f)
        meta = dict(db.execute("SELECT key, value FROM meta"))
        db.close()
        meta.pop("about", None)
        meta.update(file=f.name, size=f.stat().st_size)
        items.append(meta)
    (folder / "comentarios.json").write_text(json.dumps(items, ensure_ascii=False, indent=1), encoding="utf-8")
    return items


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--listar", type=Path, help="mods.d.tar.gz de CrossWire")
    p.add_argument("--catalogo", type=Path, help="Carpeta con comentario-*.sqlite: escribe comentarios.json")
    p.add_argument("modulo", nargs="?", type=Path, help="ZIP del módulo SWORD")
    p.add_argument("salida", nargs="?", type=Path)
    a = p.parse_args(argv)
    if a.listar:
        for c in sorted(list_repository(a.listar), key=lambda c: (c.get("lang", ""), c["_id"])):
            pd = "DP " if is_public_domain(c) else "   "
            print(f"{pd}{c.get('lang', '?'):<6} {c['_id']:<16} {c.get('description', '')[:70]}  [{c.get('distributionlicense', '')[:40]}]")
        return 0
    if a.catalogo:
        items = write_catalog(a.catalogo)
        print(f"{len(items)} comentarios en el catálogo")
        return 0 if items else 1
    import tempfile
    import zipfile

    with tempfile.TemporaryDirectory() as tmp:
        zipfile.ZipFile(a.modulo).extractall(tmp)
        confs = [parse_conf(f.read_text("utf-8", "replace")) for f in Path(tmp, "mods.d").glob("*.conf")]
        a.salida.mkdir(parents=True, exist_ok=True)
        done = 0
        for conf in confs:
            if not is_commentary(conf) or not is_public_domain(conf):
                print(f"OMITIDO {conf.get('_id')}: no es un comentario de dominio público")
                continue
            meta = convert(Path(tmp), conf, a.salida / f"comentario-{conf['_id']}.sqlite")
            print(f"OK {meta['id']} {meta['language']} {meta['entries']} entradas {meta['size'] / 1048576:.1f} MB")
            done += 1
    return 0 if done else 1


if __name__ == "__main__":
    sys.exit(main())
