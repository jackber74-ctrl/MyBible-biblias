#!/usr/bin/env python3
"""Convierte una traducción bíblica en USFM (por ejemplo, de eBible.org) en un
paquete SQLite listo para la app: libros, versículos, títulos de sección,
búsqueda de texto completo (FTS5) y metadatos de licencia y canon.

Uso:
    python usfm_to_sqlite.py CARPETA_USFM salida.sqlite \
        --id spaRV1909 --nombre "Reina-Valera 1909" --idioma es \
        --licencia "Dominio público" [--licencia-url URL] [--derivadas si|no]
"""
from __future__ import annotations

import argparse
import json
import re
import sqlite3
import sys
from dataclasses import dataclass, field
from pathlib import Path

# Orden canónico y nombres de los libros (códigos USFM / Paratext).
PROTESTANT_OT = [
    "GEN", "EXO", "LEV", "NUM", "DEU", "JOS", "JDG", "RUT", "1SA", "2SA",
    "1KI", "2KI", "1CH", "2CH", "EZR", "NEH", "EST", "JOB", "PSA", "PRO",
    "ECC", "SNG", "ISA", "JER", "LAM", "EZK", "DAN", "HOS", "JOL", "AMO",
    "OBA", "JON", "MIC", "NAM", "HAB", "ZEP", "HAG", "ZEC", "MAL",
]
NT = [
    "MAT", "MRK", "LUK", "JHN", "ACT", "ROM", "1CO", "2CO", "GAL", "EPH",
    "PHP", "COL", "1TH", "2TH", "1TI", "2TI", "TIT", "PHM", "HEB", "JAS",
    "1PE", "2PE", "1JN", "2JN", "3JN", "JUD", "REV",
]
# Deuterocanónicos del canon católico (las adiciones a Ester y Daniel
# aparecen como ESG o como capítulos extra en EST/DAN; ver detect_canon).
CATHOLIC_DC = ["TOB", "JDT", "1MA", "2MA", "WIS", "SIR", "BAR"]
CATHOLIC_ADDITIONS = ["ESG", "LJE", "S3Y", "SUS", "BEL", "DAG"]
# Libros que solo aparecen en cánones ortodoxos u otras tradiciones.
ORTHODOX_EXTRA = ["1ES", "2ES", "3MA", "4MA", "MAN", "PS2", "ODA", "PSS", "EZA", "5EZ", "6EZ"]

ALL_KNOWN = PROTESTANT_OT + CATHOLIC_DC + CATHOLIC_ADDITIONS + ORTHODOX_EXTRA + NT
BOOK_ORDER = {code: i for i, code in enumerate(PROTESTANT_OT + CATHOLIC_DC + CATHOLIC_ADDITIONS + ORTHODOX_EXTRA + NT)}

# Notas al pie, referencias cruzadas y otras notas: se quitan del texto.
NOTE_RE = re.compile(r"\\(f|fe|x|ef|ex)\s.*?\\\1\*", re.DOTALL)
# \w palabra|strong="H1234"\w*  -> palabra (el Strong se guarda aparte en el futuro)
WORD_ATTR_RE = re.compile(r"\\\+?w\s+([^|\\]*?)(\|[^\\]*)?\\\+?w\*")
# Cualquier otro marcador de carácter: \nd Señor\nd*, \add ...\add*, \+wj ...
CHAR_MARKER_RE = re.compile(r"\\\+?[a-z0-9]+\*?\s?")
MULTISPACE_RE = re.compile(r"\s+")

HEADING_MARKERS = {"s", "s1", "s2", "s3", "ms", "ms1", "ms2", "mr", "sr", "d"}


@dataclass
class Book:
    code: str
    name: str = ""
    verses: list[tuple[int, int, str]] = field(default_factory=list)  # (cap, vers, texto)
    headings: list[tuple[int, int, str]] = field(default_factory=list)  # (cap, antes_de_vers, texto)


def clean_text(raw: str) -> str:
    text = NOTE_RE.sub("", raw)
    text = WORD_ATTR_RE.sub(r"\1", text)
    text = CHAR_MARKER_RE.sub("", text)
    return MULTISPACE_RE.sub(" ", text).strip()


def parse_usfm(content: str) -> Book | None:
    book: Book | None = None
    chapter = 0
    current_verse: list | None = None  # [cap, vers, partes]
    pending_headings: list[str] = []  # títulos que van antes del próximo versículo

    def flush():
        nonlocal current_verse
        if book is not None and current_verse is not None:
            text = clean_text(" ".join(current_verse[2]))
            if text:
                book.verses.append((current_verse[0], current_verse[1], text))
        current_verse = None

    # Separa en tokens por marcador de párrafo al inicio de línea o \c / \v en cualquier sitio.
    for line in content.splitlines():
        line = line.strip()
        if not line:
            continue
        # Un mismo renglón puede traer varios \v.
        for piece in re.split(r"(?=\\v\s)|(?=\\c\s)", line):
            piece = piece.strip()
            if not piece:
                continue
            m = re.match(r"\\([a-z0-9]+\*?)\s*(.*)", piece, re.DOTALL)
            if not m:
                if current_verse is not None:
                    current_verse[2].append(piece)
                continue
            marker, rest = m.group(1), m.group(2)
            if marker == "id":
                code = rest.split()[0].upper() if rest else ""
                book = Book(code=code)
            elif book is None:
                continue
            elif marker in ("toc2", "h") and not book.name:
                book.name = rest.strip()
            elif marker == "toc1" and not book.name:
                book.name = rest.strip()
            elif marker == "c":
                flush()
                chapter = int(re.match(r"\d+", rest).group())
            elif marker == "v":
                flush()
                vm = re.match(r"(\d+)(?:[-–]\d+)?[a-z]?\s*(.*)", rest, re.DOTALL)
                if vm:
                    current_verse = [chapter, int(vm.group(1)), [vm.group(2)]]
                    for h in pending_headings:
                        book.headings.append((chapter, current_verse[1], h))
                    pending_headings.clear()
            elif marker in HEADING_MARKERS:
                flush()
                if chapter and clean_text(rest):
                    pending_headings.append(clean_text(rest))
            elif current_verse is not None and marker in ("p", "m", "q", "q1", "q2", "q3", "pi", "pi1", "li", "li1", "li2", "nb", "pmo", "pc", "qc", "mi"):
                current_verse[2].append(rest)
            # Otros marcadores (introducciones, \rem, \toc3, etc.) se ignoran.
    flush()
    return book


def detect_canon(codes: set[str]) -> str:
    """Devuelve la etiqueta de canon a partir de los libros presentes."""
    has_ot = any(c in codes for c in PROTESTANT_OT)
    has_nt = any(c in codes for c in NT)
    full_ot = all(c in codes for c in PROTESTANT_OT)
    full_nt = all(c in codes for c in NT)
    dc = [c for c in CATHOLIC_DC if c in codes]
    ortho = [c for c in ORTHODOX_EXTRA if c in codes]

    if not (full_ot and full_nt):
        if has_nt and not has_ot:
            return "nt"  # solo Nuevo Testamento
        if has_ot and not has_nt:
            return "at"  # solo Antiguo Testamento
        return "parcial"
    if not dc and not ortho:
        return "protestante"
    if ortho:
        return "ortodoxa"
    if len(dc) == len(CATHOLIC_DC):
        return "catolica"
    return "con_deuterocanonicos_parcial"


CANON_LABELS = {
    "protestante": "Protestante (66 libros)",
    "catolica": "Católica (73 libros, con deuterocanónicos)",
    "ortodoxa": "Ortodoxa (con deuterocanónicos y libros adicionales)",
    "con_deuterocanonicos_parcial": "Incluye algunos deuterocanónicos",
    "nt": "Solo Nuevo Testamento",
    "at": "Solo Antiguo Testamento",
    "parcial": "Parcial (porciones)",
}

SCHEMA = """
CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE books (
    code TEXT PRIMARY KEY, name TEXT NOT NULL, ord INTEGER NOT NULL,
    testament TEXT NOT NULL, deuterocanonical INTEGER NOT NULL DEFAULT 0,
    chapters INTEGER NOT NULL
);
CREATE TABLE verses (
    id INTEGER PRIMARY KEY, book TEXT NOT NULL REFERENCES books(code),
    chapter INTEGER NOT NULL, verse INTEGER NOT NULL, text TEXT NOT NULL,
    UNIQUE (book, chapter, verse)
);
CREATE TABLE headings (
    book TEXT NOT NULL, chapter INTEGER NOT NULL, before_verse INTEGER NOT NULL, text TEXT NOT NULL
);
CREATE VIRTUAL TABLE verses_fts USING fts5(
    text, content='verses', content_rowid='id', tokenize='unicode61 remove_diacritics 2'
);
"""


def testament_of(code: str) -> str:
    return "NT" if code in NT else "AT"


def build_package(books: list[Book], out: Path, meta: dict) -> dict:
    if out.exists():
        out.unlink()
    books = sorted(books, key=lambda b: BOOK_ORDER.get(b.code, 10_000))
    codes = {b.code for b in books}
    canon = detect_canon(codes)
    meta = {**meta, "canon": canon, "canon_label": CANON_LABELS[canon],
            "books": len(books), "verses": sum(len(b.verses) for b in books),
            "has_deuterocanon": str(any(c in codes for c in CATHOLIC_DC + ORTHODOX_EXTRA)).lower()}

    con = sqlite3.connect(out)
    con.executescript(SCHEMA)
    con.executemany("INSERT INTO meta VALUES (?, ?)", [(k, str(v)) for k, v in meta.items()])
    for ordinal, b in enumerate(books):
        chapters = max((c for c, _, _ in b.verses), default=0)
        con.execute(
            "INSERT INTO books VALUES (?, ?, ?, ?, ?, ?)",
            (b.code, b.name or b.code, ordinal, testament_of(b.code),
             int(b.code in CATHOLIC_DC + CATHOLIC_ADDITIONS + ORTHODOX_EXTRA), chapters),
        )
        con.executemany(
            "INSERT OR REPLACE INTO verses (book, chapter, verse, text) VALUES (?, ?, ?, ?)",
            [(b.code, c, v, t) for c, v, t in b.verses],
        )
        con.executemany("INSERT INTO headings VALUES (?, ?, ?, ?)", [(b.code, c, v, t) for c, v, t in b.headings])
    con.execute("INSERT INTO verses_fts(verses_fts) VALUES ('rebuild')")
    con.commit()
    con.execute("VACUUM")
    con.close()
    return meta


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("usfm_dir", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--id", required=True, help="Identificador corto, p. ej. spaRV1909")
    p.add_argument("--nombre", required=True)
    p.add_argument("--idioma", required=True, help="Código BCP-47, p. ej. es, en, pt-BR")
    p.add_argument("--licencia", required=True, help="Dominio público, CC BY-SA 4.0, ...")
    p.add_argument("--licencia-url", default="")
    p.add_argument("--derivadas", choices=["si", "no"], default="no",
                   help="¿La licencia permite obras derivadas (p. ej. traducción automática)?")
    p.add_argument("--anio", default="")
    args = p.parse_args(argv)

    files = sorted(f for f in args.usfm_dir.iterdir() if f.suffix.lower() in (".usfm", ".sfm", ".ptx"))
    if not files:
        print(f"No hay archivos USFM en {args.usfm_dir}", file=sys.stderr)
        return 1
    books = []
    for f in files:
        b = parse_usfm(f.read_text(encoding="utf-8-sig"))
        # FRT, GLO, etc. (introducciones y glosarios) no son libros bíblicos.
        if b and b.code in ALL_KNOWN and b.verses:
            books.append(b)
    meta = build_package(books, args.output, {
        "id": args.id, "name": args.nombre, "language": args.idioma, "year": args.anio,
        "license": args.licencia, "license_url": args.licencia_url,
        "derivatives_allowed": args.derivadas == "si", "schema_version": 1,
    })
    print(json.dumps(meta, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
