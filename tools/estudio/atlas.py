#!/usr/bin/env python3
"""Genera atlas.sqlite: personas y lugares de la Biblia en los siete idiomas de la app, con su
familia, sus pasajes, su ubicación, los viajes principales y el mapa base.

Uso:
    python atlas.py carpeta/ACAI carpeta/AquiferOpenBibleDictionary/spa salida/ TAHOT*.txt

Fuentes: ACAI (Mission Mutual, CC BY-SA 4.0), ubicaciones de OpenBible.info (CC BY 4.0) y mapa de
Natural Earth (dominio público). Los TAHOT de STEPBible solo sirven para pasar la numeración de
versículos hebrea, que usa ACAI, a la que usa la app.
"""
from __future__ import annotations

import json
import re
import sqlite3
import sys
from difflib import SequenceMatcher
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from aquifer import BOOKS, load, norm, split_heading, to_text  # noqa: E402
from diccionario import leer, leer_versificacion  # noqa: E402

HERE = Path(__file__).parent
LICENSE = "CC BY-SA 4.0"
SOURCE = (
    "ACAI © 2025 Mission Mutual (CC BY-SA 4.0). Ubicaciones: OpenBible.info (CC BY 4.0). "
    "Mapa: Natural Earth (dominio público)"
)
# Código ISO 639-3 de ACAI -> idioma de la app.
LANGS = {"spa": "es", "eng": "en", "por": "pt", "fra": "fr", "zhs": "zh", "arb": "ar", "hin": "hi"}
ROUTE_LANGS = ["es", "en", "pt", "fr", "zh", "ar", "hi"]
COORD_SOURCES = ["obi", "biblica-maps", "recogito", "vizbible"]

SCHEMA = """
CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
-- kind: 'person' o 'place'. safe: 1 si la ubicación es segura, 0 si se discute.
-- topic: título del artículo en temas.sqlite, si lo hay.
CREATE TABLE entities (
    id INTEGER PRIMARY KEY, slug TEXT NOT NULL UNIQUE, kind TEXT NOT NULL, gender TEXT, type TEXT,
    lat REAL, lon REAL, safe INTEGER, modern TEXT, topic TEXT, verses INTEGER NOT NULL
);
CREATE TABLE names (
    entity INTEGER NOT NULL, lang TEXT NOT NULL, name TEXT NOT NULL, norm TEXT NOT NULL,
    description TEXT NOT NULL, PRIMARY KEY (entity, lang)
) WITHOUT ROWID;
CREATE TABLE refs (
    entity INTEGER NOT NULL, book TEXT NOT NULL, chapter INTEGER NOT NULL, verse INTEGER NOT NULL
);
-- rel: father, mother, partner, child, sibling, birth, death, near.
CREATE TABLE links (entity INTEGER NOT NULL, rel TEXT NOT NULL, other INTEGER NOT NULL);
CREATE TABLE routes (id TEXT NOT NULL, ord INTEGER NOT NULL, line INTEGER NOT NULL, lang TEXT NOT NULL, title TEXT NOT NULL);
CREATE TABLE stops (
    route TEXT NOT NULL, ord INTEGER NOT NULL, entity INTEGER NOT NULL,
    book TEXT NOT NULL, chapter INTEGER NOT NULL, verse INTEGER NOT NULL
);
-- points: «lon lat lon lat…» en milésimas de grado.
CREATE TABLE shapes (kind TEXT NOT NULL, points TEXT NOT NULL);
"""


def as_list(x) -> list:
    return x if isinstance(x, list) else [x] if x else []


def read_entities(root: Path) -> dict[str, dict]:
    out = {}
    for folder in ("people", "places"):
        for f in sorted((root / folder / "json").glob("*.json")):
            data = json.loads(f.read_text("utf-8"))
            for e in as_list(data):
                if e.get("id") and e.get("type") in ("person", "place"):
                    out[e["id"]] = e
    return out


def read_locations(path: Path) -> dict[str, tuple[float, float, int, str]]:
    out = {}
    for ln in path.read_text("utf-8").splitlines():
        if ln and not ln.startswith("#"):
            oid, lat, lon, safe, modern = (ln.split("\t") + [""])[:5]
            out[oid] = (float(lat), float(lon), int(safe), modern)
    return out


def location(e: dict, known: dict) -> tuple:
    """(lat, lon, segura, nombre actual). Un lugar con varias identificaciones usa la más segura."""
    sources = e.get("alternate_sources") or {}
    # Los lugares con homónimos (Betel, Antioquía...) no traen el id de OpenBible.info, pero sí el de TIPNR.
    for key in ("obi", "tipnr"):
        found = [known[i] for o in as_list(sources.get(key)) for i in [o.split("|")[-1]] if i in known]
        if found:
            return max(found, key=lambda x: x[2])
    geo = e.get("geocoordinates") or {}
    for src in COORD_SOURCES:
        try:
            return float(geo[src]["lat"]), float(geo[src]["lon"]), 0, ""
        except (KeyError, TypeError, ValueError):
            continue
    return None, None, None, ""


def bcv(ref: str, mapping: dict) -> tuple[str, int, int] | None:
    m = re.match(r"^(\d{2})(\d{3})(\d{3})$", str(ref))
    if not m or not 1 <= int(m[1]) <= 66:
        return None
    key = (BOOKS[int(m[1]) - 1], int(m[2]), int(m[3]))
    book, c, v = mapping.get(key, key)
    return (book, c, max(v, 1)) if c else None


def topic_titles(folder: Path) -> dict[str, str]:
    """Id del artículo original del diccionario -> título en temas.sqlite."""
    meta, articles = load(folder)
    by_content = {}
    for a in articles:
        text = to_text(a["content"])
        if a["title"] and text:
            by_content[str(a.get("content_id"))] = split_heading(a["title"], text)[0]
    out = dict(by_content)
    for cid, a in (meta.get("article_metadata") or {}).items():
        ids = [str(cid)] + [str(x.get("content_id")) for x in (a.get("localizations") or {}).values()]
        title = next((by_content[i] for i in ids if i in by_content), None)
        if title:
            out.update({i: title for i in ids})
    return out


def best_topic(titles: list[str], name: str) -> str | None:
    """ACAI enlaza varios artículos («Pedro, Primera Carta de», «Pedro, el Apóstol»): el que mejor
    corresponde al nombre, o ninguno si no se parecen («Irón», la ciudad, enlaza «Hierro»)."""
    def words(s: str) -> str:
        return " ".join(re.findall(r"\w+", norm(s)))

    def base(s: str) -> str:
        return words(re.split(r"[(,]", s)[0])

    def rank(title: str) -> tuple:
        same = 0 if words(title) == words(name) else 1 if words(title) == base(name) else 2
        person = 0 if re.search(r"\((persona|lugar)\)|ap[oó]stol", title.lower()) else 1
        return same, base(title) != base(name), person, len(title)

    def alike(title: str) -> bool:
        return base(name) in words(title) or max(
            SequenceMatcher(None, w, base(name)).ratio() for w in [base(title), *words(title).split()]
        ) > 0.65

    return min((t for t in titles if words(t) and alike(t)), key=rank, default=None)


def read_routes(path: Path) -> list[dict]:
    routes = []
    for ln in path.read_text("utf-8").splitlines():
        if not ln or ln.startswith("#"):
            continue
        p = ln.split("\t")
        if p[0] == "ruta":
            titles = p[3].split("|")
            assert len(titles) == len(ROUTE_LANGS), f"Faltan títulos en {p[1]}"
            routes.append({"id": p[1], "line": int(p[2]), "titles": dict(zip(ROUTE_LANGS, titles)), "stops": []})
        else:
            m = re.match(r"^(\w{3}) (\d+):(\d+)$", p[1])
            assert m and m[1] in BOOKS, f"Pasaje mal escrito: {ln}"
            routes[-1]["stops"].append((p[0], m[1], int(m[2]), int(m[3]), p[2].split(" (")[0]))
    return routes


def build(entities: dict, locations: dict, mapping: dict, topics: dict, routes: list, base: dict, out: Path) -> dict:
    def primary(eid: str) -> str | None:
        seen = set()
        while eid in entities and eid not in seen:
            seen.add(eid)
            nxt = entities[eid].get("primary_id") or eid
            if nxt == eid:
                return eid
            eid = nxt
        return None

    refs: dict[str, set] = {}
    obi: dict[str, str] = {}
    for eid, e in entities.items():
        main = primary(eid)
        if not main:
            continue
        found = {bcv(r, mapping) for r in as_list(e.get("references")) + as_list(e.get("key_references"))}
        refs.setdefault(main, set()).update(found - {None})
        for o in as_list((e.get("alternate_sources") or {}).get("obi")):
            if e["type"] == "place" and (eid == main or o not in obi):
                obi[o] = main

    def names(e: dict) -> dict[str, tuple[str, str]]:
        res = {}
        for code, lang in LANGS.items():
            loc = (e.get("localizations") or {}).get(code) or {}
            name = (loc.get("preferred_label") or "").strip()
            text = next((d["description"].strip() for d in loc.get("descriptions") or [] if d.get("description")), "")
            if name:
                res[lang] = (name[0].upper() + name[1:], text)  # «monte Sinaí» -> «Monte Sinaí»
        return res

    keep = sorted(e for e in refs if refs[e] and entities[e]["type"] in ("person", "place") and names(entities[e]))
    ids = {eid: n for n, eid in enumerate(keep, 1)}
    rows, name_rows, ref_rows, links = [], [], [], set()
    for eid, n in ids.items():
        e = entities[eid]
        lat = lon = safe = None
        modern = ""
        kind = None
        if e["type"] == "place":
            lat, lon, safe, modern = location(e, locations)
            kind = next(iter(as_list((e.get("place_types") or {}).get("acai"))), "").strip() or None
        aq = [a.split("|") for a in as_list((e.get("alternate_sources") or {}).get("aquifer"))]
        topic = best_topic([topics[a[0]] for a in aq if a[-1] == "TyndaleBibleDictionary" and a[0] in topics],
                           names(e).get("es", ("",))[0])
        rows.append((n, eid, e["type"], e.get("gender"), kind, lat, lon, safe, modern or None, topic, len(refs[eid])))
        name_rows += [(n, lang, nm, norm(nm), text) for lang, (nm, text) in names(e).items()]
        ref_rows += [(n, *r) for r in sorted(refs[eid], key=lambda r: (BOOKS.index(r[0]), *r[1:]))]
        places = e.get("related_places") or {}
        for rel, others in (
            ("father", e.get("father")), ("mother", e.get("mother")), ("partner", e.get("partners")),
            ("child", e.get("offspring")), ("sibling", e.get("siblings")),
            ("birth", places.get("birth_place")), ("death", places.get("death_place")),
            ("near", as_list(e.get("nearby_places")) + as_list(e.get("associated_places"))),
        ):
            for o in as_list(others):
                other = ids.get(primary(o) or "")
                if other and other != n:
                    links.add((n, rel, other))
    route_rows, stop_rows, missing = [], [], []

    def by_name(english: str, ref: tuple) -> str | None:
        """El lugar con ese nombre en inglés que aparece en el pasaje; si no hay, el más citado."""
        def plain(x: str) -> str:
            return re.sub(r"[^a-z]|mount|\bmt\b", "", x.lower())
        found = [
            eid for eid in keep if entities[eid]["type"] == "place"
            and plain(english) in (plain(eid.split(":")[1]), plain(names(entities[eid]).get("en", ("",))[0]))
        ]
        return max(found, key=lambda eid: (ref in refs[eid], len(refs[eid])), default=None)

    for k, r in enumerate(routes):
        route_rows += [(r["id"], k, r["line"], lang, t) for lang, t in r["titles"].items()]
        for i, (oid, *ref, english) in enumerate(r["stops"]):
            # Sin id de OpenBible.info se busca por su nombre y el pasaje.
            eid = obi[oid] if obi.get(oid) in ids else by_name(english, tuple(ref))
            if eid not in ids:
                near = [(k, e.get("primary_id"), len(as_list(e.get("references")))) for k, e in entities.items()
                        if english.split()[-1].lower() in k.lower()]
                missing.append(f"{r['id']}: {english} {oid} {ref}; parecidos: {near[:6]}")
                continue
            stop_rows.append((r["id"], i, ids[eid], *ref))
    if missing:
        raise SystemExit("Viajes con lugares que no están en ACAI:\n" + "\n".join(missing))
    shapes = [
        (kind, " ".join(f"{round(x * 1000)} {round(y * 1000)}" for x, y in line))
        for kind in ("land", "lakes", "rivers") for line in base[kind]
    ]
    out.parent.mkdir(parents=True, exist_ok=True)
    out.unlink(missing_ok=True)
    db = sqlite3.connect(out)
    db.executescript(SCHEMA)
    for table, data in (
        ("entities", rows), ("names", name_rows), ("refs", ref_rows), ("links", sorted(links)),
        ("routes", route_rows), ("stops", stop_rows), ("shapes", shapes),
    ):
        if data:
            db.executemany(f"INSERT INTO {table} VALUES ({','.join('?' * len(data[0]))})", data)
    db.execute("CREATE INDEX refs_entity ON refs(entity)")
    db.execute("CREATE INDEX refs_ref ON refs(book, chapter, verse)")
    db.execute("CREATE INDEX links_entity ON links(entity)")
    db.executemany("INSERT INTO meta VALUES (?, ?)", {
        "kind": "atlas", "license": LICENSE, "source": SOURCE, "schema_version": "1",
        "region": " ".join(map(str, base["region"])),
    }.items())
    db.commit()
    db.execute("VACUUM")
    db.close()
    return {
        "personas": sum(r[2] == "person" for r in rows), "lugares": sum(r[2] == "place" for r in rows),
        "con mapa": sum(r[5] is not None for r in rows), "segura": sum(r[7] == 1 for r in rows),
        "con artículo": sum(r[9] is not None for r in rows), "en español": sum(r[1] == "es" for r in name_rows),
        "pasajes": len(ref_rows), "lazos": len(links),
    }


def main(argv: list[str]) -> int:
    if len(argv) < 3:
        print(__doc__)
        return 2
    acai, dictionary, out = map(Path, argv[:3])
    if "by-sa" not in (acai / "LICENSE.md").read_text("utf-8").lower().replace(" ", "-"):
        raise SystemExit("ACAI no declara la licencia CC BY-SA: no se convierte.")
    mapping = {}
    for f in argv[3:]:
        mapping.update(leer_versificacion(leer(f)))
    r = build(
        read_entities(acai), read_locations(HERE / "ubicaciones.tsv"), mapping, topic_titles(dictionary),
        read_routes(HERE / "rutas.tsv"), json.loads((HERE / "mapa_base.json").read_text("utf-8")), out / "atlas.sqlite",
    )
    print("atlas: " + ", ".join(f"{v} {k}" for k, v in r.items()) + f", {len(mapping)} versículos renumerados")
    return 0 if r["personas"] >= 1000 and r["lugares"] >= 500 else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
