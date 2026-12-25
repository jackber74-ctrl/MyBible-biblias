#!/usr/bin/env python3
"""Convierte los recursos abiertos de Bible Aquifer (CC BY-SA 4.0) en paquetes para la app.

Uso:
    python aquifer.py notas  carpeta/spa salida/      # comentario-<id>.sqlite
    python aquifer.py temas  carpeta/spa salida/      # temas.sqlite (diccionario bíblico por temas)

La carpeta es la de un idioma del repositorio del recurso: trae metadata.json y los
artículos en json/. Formato: https://github.com/BibleAquifer/docs
"""
from __future__ import annotations

import argparse
import json
import re
import sqlite3
import sys
import unicodedata
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from comentarios import SCHEMA, to_text  # noqa: E402
from libros import OSIS_TO_USFM  # noqa: E402

BOOKS = list(OSIS_TO_USFM.values())
END = 999  # «hasta el final del capítulo»

# Un pasaje de varios capítulos se repite en cada uno, pero la introducción a un libro
# entero (que abarca decenas) solo se muestra en el primero.
MAX_CHAPTERS = 3

LICENSE = "CC BY-SA 4.0"

NOTES_ID = "AquiferNotasEs"
NOTES_NAME = "Notas de estudio abiertas (Aquifer)"
NOTES_SOURCE = (
    "Aquifer Open Study Notes © 2026 Mission Mutual, adaptación de Tyndale Open Study Notes "
    "© 2023 Tyndale House Publishers. Licencia CC BY-SA 4.0"
)
TOPICS_SOURCE = (
    "Aquifer Open Bible Dictionary © 2026 Mission Mutual, adaptación de Tyndale Open Bible Dictionary "
    "© 2023 Tyndale House Publishers. Licencia CC BY-SA 4.0"
)

_USFM = re.compile(r"^\s*([1-3A-Z]{3})\s+(\d+)(?::(\d+))?")
_NUM = re.compile(r"^(\d{2})(\d{3})(\d{3})$")
_IS_REF = re.compile(r"\d+[:.]\d+")

TOPICS_SCHEMA = """
CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE topics (id INTEGER PRIMARY KEY, title TEXT NOT NULL, norm TEXT NOT NULL, text TEXT NOT NULL);
CREATE TABLE refs (
    topic INTEGER NOT NULL, book TEXT NOT NULL, chapter INTEGER NOT NULL,
    verse_start INTEGER NOT NULL, verse_end INTEGER NOT NULL
);
"""


def norm(s: str) -> str:
    s = unicodedata.normalize("NFD", s.lower())
    return "".join(ch for ch in s if unicodedata.category(ch) != "Mn").strip()


_SMALL = {"de", "del", "la", "las", "el", "los", "y", "e", "o", "en", "a", "al", "con", "por", "para", "un", "una"}


def split_heading(title: str, text: str) -> tuple[str, str]:
    """El artículo empieza repitiendo su título en mayúsculas («VARA DE AARÓN*»). Se quita del
    texto; si el título del recurso quedó en inglés («Aaron’s Rod»), se usa el del artículo."""
    head, _, rest = text.partition("\n")
    clean = head.replace("*", "").strip()
    rest = rest.strip()
    if not rest or not clean or len(clean) > 90:
        return title, text
    if norm(clean) == norm(title):
        return title, rest
    if clean != clean.upper() or clean == clean.lower():
        return title, text
    words = [w if w in _SMALL and i else w[:1].upper() + w[1:] for i, w in enumerate(clean.lower().split())]
    return " ".join(words), rest


def parse_ref(usfm: str | None, number: str | None) -> tuple[str, int, int] | None:
    """Prefiere la referencia USFM: no depende de cómo se numeren los libros."""
    m = _USFM.match(usfm or "")
    if m and m[1] in BOOKS:
        return m[1], int(m[2]), int(m[3] or 0)
    m = _NUM.match(number or "")
    if m and 1 <= int(m[1]) <= 66:
        return BOOKS[int(m[1]) - 1], int(m[2]), int(m[3])
    return None


def passages(article: dict) -> list[tuple[str, int, int, str, int, int]]:
    """Pasajes de un artículo: (libro, capítulo, versículo, libro final, capítulo, versículo)."""
    out = []
    for p in (article.get("associations") or {}).get("passage") or []:
        a = parse_ref(p.get("start_ref_usfm"), p.get("start_ref"))
        b = parse_ref(p.get("end_ref_usfm"), p.get("end_ref")) or a
        if a and b:
            out.append((*a, *b))
    if not out:
        ends = re.split(r"[–-]", str(article.get("index_reference") or ""))
        a = parse_ref(None, ends[0])
        b = parse_ref(None, ends[-1]) or a
        if a and b:
            out.append((*a, *b))
    return out


def by_chapter(passage, limit: int = MAX_CHAPTERS) -> list[tuple[str, int, int, int]]:
    """Reparte un pasaje en filas de un solo capítulo: (libro, capítulo, desde, hasta)."""
    book, c1, v1, book2, c2, v2 = passage
    c1, v1 = max(c1, 1), max(v1, 1)
    if book2 != book or c2 < c1 or c2 - c1 >= limit:
        return [(book, c1, v1, END)]
    if c1 == c2:
        return [(book, c1, v1, max(v2, v1) if v2 else END)]
    rows = [(book, c1, v1, END)]
    rows += [(book, c, 1, END) for c in range(c1 + 1, c2)]
    rows.append((book, c2, 1, v2 or END))
    return rows


def load(folder: Path) -> tuple[dict, list[dict]]:
    meta = json.loads((folder / "metadata.json").read_text("utf-8"))
    titles = {}
    for cid, a in (meta.get("article_metadata") or {}).items():
        for loc in (a.get("localizations") or {}).values():
            if loc.get("title") and loc.get("language") == "spa":
                titles[str(loc.get("content_id") or cid)] = loc["title"]
    articles = []
    for f in sorted((folder / "json").glob("*.json")):
        data = json.loads(f.read_text("utf-8"))
        for a in data if isinstance(data, list) else [data]:
            if not isinstance(a.get("content"), str) or a.get("media_type", "Text") != "Text":
                continue
            a["title"] = (a.get("title") or titles.get(str(a.get("content_id"))) or "").strip()
            articles.append(a)
    return meta, articles


def check_license(meta: dict) -> None:
    """No convierte nada si el recurso deja de ser CC BY-SA."""
    text = json.dumps((meta.get("resource_metadata") or {}).get("license_info") or {}).lower()
    if "by-sa" not in text:
        raise SystemExit("El recurso no declara la licencia CC BY-SA: no se convierte.")


def _save(out: Path, schema: str, meta: dict, inserts: list[tuple[str, list]], indexes: list[str]) -> None:
    out.parent.mkdir(parents=True, exist_ok=True)
    out.unlink(missing_ok=True)
    db = sqlite3.connect(out)
    db.executescript(schema)
    for sql, rows in inserts:
        db.executemany(sql, rows)
    for sql in indexes:
        db.execute(sql)
    db.executemany("INSERT INTO meta VALUES (?, ?)", list(meta.items()))
    db.commit()
    db.execute("VACUUM")
    db.close()


def convert_notes(folder: Path, out_dir: Path) -> dict:
    meta, articles = load(folder)
    check_license(meta)
    rows = []
    for a in articles:
        text = to_text(a["content"])
        if not text:
            continue
        if a["title"] and not _IS_REF.search(a["title"]) and not text.startswith(a["title"]):
            text = f"{a['title']}\n\n{text}"
        rows += [(*r, text) for p in passages(a) for r in by_chapter(p)]
    rows = sorted(set(rows), key=lambda r: (BOOKS.index(r[0]), *r[1:]))
    info = {
        "kind": "comentario",
        "id": NOTES_ID,
        "name": NOTES_NAME,
        "language": "es",
        "license": LICENSE,
        "source": NOTES_SOURCE,
        "about": to_text((meta.get("resource_metadata") or {}).get("adaptation_notice") or "")[:2000],
        "entries": str(len(rows)),
        "schema_version": "1",
    }
    _save(
        out_dir / f"comentario-{NOTES_ID}.sqlite",
        SCHEMA,
        info,
        [("INSERT INTO entries VALUES (?,?,?,?,?)", rows)],
        ["CREATE INDEX entries_ref ON entries(book, chapter, verse_start)"],
    )
    return {"articles": len(articles), "rows": len(rows), "books": Counter(r[0] for r in rows)}


def convert_topics(folder: Path, out_dir: Path) -> dict:
    meta, articles = load(folder)
    check_license(meta)
    topics, refs = [], []
    for a in articles:
        text = to_text(a["content"])
        if not a["title"] or not text:
            continue
        title, text = split_heading(a["title"], text)
        n = len(topics) + 1
        topics.append((n, title, norm(title), text))
        found = {r for p in passages(a) for r in by_chapter(p)}
        refs += [(n, *r) for r in sorted(found, key=lambda r: (BOOKS.index(r[0]), *r[1:]))]
    info = {
        "kind": "temas",
        "language": "es",
        "license": LICENSE,
        "source": TOPICS_SOURCE,
        "entries": str(len(topics)),
        "schema_version": "1",
    }
    _save(
        out_dir / "temas.sqlite",
        TOPICS_SCHEMA,
        info,
        [("INSERT INTO topics VALUES (?,?,?,?)", topics), ("INSERT INTO refs VALUES (?,?,?,?,?)", refs)],
        ["CREATE INDEX topics_norm ON topics(norm)", "CREATE INDEX refs_ref ON refs(book, chapter, verse_start)"],
    )
    return {"articles": len(articles), "rows": len(topics), "books": Counter(r[1] for r in refs)}


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("tipo", choices=["notas", "temas"])
    p.add_argument("carpeta", type=Path)
    p.add_argument("salida", type=Path)
    p.add_argument("--minimo", type=int, default=1, help="falla si salen menos entradas")
    a = p.parse_args(argv)
    r = (convert_notes if a.tipo == "notas" else convert_topics)(a.carpeta, a.salida)
    print(f"{a.tipo}: {r['articles']} artículos leídos, {r['rows']} entradas, {len(r['books'])} de 66 libros")
    print("  " + " ".join(f"{b}:{r['books'].get(b, 0)}" for b in BOOKS))
    return 0 if r["rows"] >= a.minimo else 1


if __name__ == "__main__":
    sys.exit(main())
