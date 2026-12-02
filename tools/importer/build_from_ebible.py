#!/usr/bin/env python3
"""Descarga de eBible.org las Biblias de libre redistribución de los idiomas
elegidos y las convierte en paquetes SQLite con usfm_to_sqlite.py.

Uso:
    python build_from_ebible.py translations.csv salida/ --idiomas spa,eng,por
    python build_from_ebible.py translations.csv salida/ --ids spaRV1909,engwebp

Escribe en salida/ un .sqlite por versión y un catalogo.json con lo que la app
necesita para listarlas antes de descargarlas.
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import sys
import tempfile
import time
import urllib.request
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import usfm_to_sqlite as conv  # noqa: E402

# eBible usa códigos ISO 639-3; la app usa BCP-47 cortos cuando existen.
ISO3_TO_APP = {
    "spa": "es", "eng": "en", "por": "pt", "fra": "fr", "rus": "ru", "cmn": "zh", "zho": "zh",
    "arb": "ar", "ara": "ar", "hin": "hi", "deu": "de", "lat": "la", "grc": "grc", "hbo": "he",
    "ita": "it", "ben": "bn",
}

USER_AGENT = "MyBible-importer/1.0"


def read_catalog(csv_text: str) -> list[dict]:
    return list(csv.DictReader(io.StringIO(csv_text)))


def is_free(row: dict) -> bool:
    return row.get("Redistributable") == "True" and row.get("downloadable", "True") == "True"


def derivatives_allowed(row: dict) -> bool:
    """Solo damos por permitidas las obras derivadas en dominio público.
    Las demás se revisan a mano (pueden ser CC BY-SA o CC BY-ND)."""
    return row.get("Copyright", "").strip().lower() == "public domain"


def select(rows: list[dict], languages: set[str], ids: set[str]) -> list[dict]:
    out = []
    for r in rows:
        if not is_free(r):
            continue
        if ids and r["translationId"] in ids:
            out.append(r)
        elif not ids and ("todos" in languages or r["languageCode"] in languages):
            out.append(r)
    return out


def fetch(url: str, attempts: int = 4) -> bytes:
    for i in range(attempts):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=120) as resp:
                return resp.read()
        except Exception:
            if i == attempts - 1:
                raise
            time.sleep(2 ** i)
    raise RuntimeError("unreachable")


def build_one(row: dict, out_dir: Path) -> dict | None:
    tid = row["translationId"]
    data = fetch(f"https://ebible.org/Scriptures/{tid}_usfm.zip")
    with tempfile.TemporaryDirectory() as tmp:
        zipfile.ZipFile(io.BytesIO(data)).extractall(tmp)
        files = [f for f in Path(tmp).rglob("*") if f.suffix.lower() in (".usfm", ".sfm")]
        books = []
        for f in sorted(files):
            b = conv.parse_usfm(f.read_text(encoding="utf-8-sig", errors="replace"))
            if b and b.code in conv.ALL_KNOWN and b.verses:
                books.append(b)
        if not books:
            return None
        out = out_dir / f"{tid}.sqlite"
        meta = conv.build_package(books, out, {
            "id": tid,
            "name": row["title"],
            "language": ISO3_TO_APP.get(row["languageCode"], row["languageCode"]),
            "language_name": row["languageName"],
            "year": "",
            "license": row["Copyright"],
            "license_url": f"https://ebible.org/{tid}/copyright.htm",
            "derivatives_allowed": derivatives_allowed(row),
            "source": row.get("publicationURL", ""),
            "schema_version": 1,
        })
    meta["file"] = out.name
    meta["size"] = out.stat().st_size
    return meta


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("catalog_csv", type=Path)
    p.add_argument("out_dir", type=Path)
    p.add_argument("--idiomas", default="", help="Códigos ISO 639-3 separados por coma, o 'todos'")
    p.add_argument("--hilos", type=int, default=1, help="Descargas en paralelo")
    p.add_argument("--ids", default="", help="translationId de eBible separados por coma")
    args = p.parse_args(argv)

    rows = read_catalog(args.catalog_csv.read_text(encoding="utf-8-sig"))
    chosen = select(rows, {x for x in args.idiomas.split(",") if x}, {x for x in args.ids.split(",") if x})
    args.out_dir.mkdir(parents=True, exist_ok=True)
    catalog, failed = [], []

    def work(row):
        try:
            return row, build_one(row, args.out_dir), None
        except Exception as e:  # una versión rota no detiene las demás
            return row, None, e

    from concurrent.futures import ThreadPoolExecutor

    with ThreadPoolExecutor(max_workers=max(1, args.hilos)) as pool:
        for row, meta, err in pool.map(work, chosen):
            if err:
                failed.append(f"{row['translationId']}: {err}")
            elif meta:
                catalog.append(meta)
                print(f"OK  {meta['id']:<14} {meta['language']:<4} {meta['canon']:<30} {meta['verses']:>6} vers. · {meta['license']}")
            else:
                failed.append(f"{row['translationId']}: sin libros")
    catalog.sort(key=lambda m: (m["language_name"], m["name"]))
    (args.out_dir / "catalogo.json").write_text(json.dumps(catalog, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\n{len(catalog)} versiones listas, {len(failed)} con error")
    for f in failed:
        print("ERROR", f)
    return 0 if catalog else 1


if __name__ == "__main__":
    sys.exit(main())
