#!/usr/bin/env python3
"""Genera el paquete "diccionario": diccionario bíblico en español de cada palabra
hebrea, aramea y griega de la Biblia, por número Strong, con sus acepciones,
dominios de significado, versículos de cada acepción y todos los versículos donde
aparece la palabra.

Fuentes:
  - UBS Dictionary of Biblical Hebrew y UBS Dictionary of the Greek New Testament,
    edición en español (© Sociedades Bíblicas Unidas, licencia CC BY-SA 4.0).
  - STEPBible.org (Tyndale House): TAHOT, TAGNT, TBESH y TBESG (CC BY 4.0), para la
    transliteración, la frecuencia, los versículos y la versificación.
  - diccionario_complementos.tsv: las palabras que UBS no trae, escritas en español
    para MyBible.
  - diccionario_rdr.tsv: cómo traduce la Versión Rey de Reyes las palabras clave.

Uso:
    python diccionario.py salida.sqlite UBSHebrew-es.json UBSGreek-es.json \
        TBESH.txt TBESG.txt TAHOT*.txt TAGNT*.txt

El paquete resultante tiene licencia CC BY-SA 4.0 (por la parte de UBS).
"""
from __future__ import annotations

import json
import re
import sqlite3
import sys
import unicodedata
from pathlib import Path

import original as o

AQUI = Path(__file__).resolve().parent

# Orden de los libros en las referencias de UBS (1 = Génesis ... 66 = Apocalipsis).
USFM = [
    "GEN", "EXO", "LEV", "NUM", "DEU", "JOS", "JDG", "RUT", "1SA", "2SA", "1KI", "2KI", "1CH", "2CH", "EZR", "NEH",
    "EST", "JOB", "PSA", "PRO", "ECC", "SNG", "ISA", "JER", "LAM", "EZK", "DAN", "HOS", "JOL", "AMO", "OBA", "JON",
    "MIC", "NAM", "HAB", "ZEP", "HAG", "ZEC", "MAL", "MAT", "MRK", "LUK", "JHN", "ACT", "ROM", "1CO", "2CO", "GAL",
    "EPH", "PHP", "COL", "1TH", "2TH", "1TI", "2TI", "TIT", "PHM", "HEB", "JAS", "1PE", "2PE", "1JN", "2JN", "3JN",
    "JUD", "REV",
]
ABREV = [
    "Gn", "Éx", "Lv", "Nm", "Dt", "Jos", "Jue", "Rt", "1 S", "2 S", "1 R", "2 R", "1 Cr", "2 Cr", "Esd", "Neh",
    "Est", "Job", "Sal", "Pr", "Ec", "Cnt", "Is", "Jer", "Lm", "Ez", "Dn", "Os", "Jl", "Am", "Abd", "Jon",
    "Mi", "Nah", "Hab", "Sof", "Hag", "Zac", "Mal", "Mt", "Mr", "Lc", "Jn", "Hch", "Ro", "1 Co", "2 Co", "Gá",
    "Ef", "Fil", "Col", "1 Ts", "2 Ts", "1 Ti", "2 Ti", "Tit", "Flm", "Heb", "Stg", "1 P", "2 P", "1 Jn", "2 Jn", "3 Jn",
    "Jud", "Ap",
]

# Categorías gramaticales del diccionario hebreo (vienen en inglés).
CATEGORIAS_HEB = {
    "noun m": "sustantivo masculino", "noun f": "sustantivo femenino", "noun c": "sustantivo común",
    "noun": "sustantivo", "name": "nombre propio", "verb": "verbo", "adj": "adjetivo", "adv": "adverbio",
    "intj": "interjección", "inter": "interrogativo", "pers.pron": "pronombre personal",
    "dem.pron": "pronombre demostrativo", "inter.pron": "pronombre interrogativo", "conj": "conjunción",
    "prep": "preposición", "neg": "negación", "noun f pl": "sustantivo femenino plural",
    "noun m pl": "sustantivo masculino plural", "noun m du": "sustantivo masculino dual",
}
CATEGORIAS_STEP = {
    "N": "sustantivo", "V": "verbo", "A": "adjetivo", "Adv": "adverbio", "ADV": "adverbio", "Prep": "preposición",
    "PREP": "preposición", "Conj": "conjunción", "CONJ": "conjunción", "Intj": "interjección", "INJ": "interjección",
    "Neg": "negación", "Part": "partícula", "PRT": "partícula", "P": "pronombre", "D": "pronombre demostrativo",
    "Cond": "conjunción condicional",
}


ABREV_GRAMATICA = [
    (r"sust\.,? ?", "sustantivo "), (r"\bm\./f\.", "masculino o femenino"), (r"\bm\./n\.", "masculino o neutro"),
    (r"\bf\./n\.", "femenino o neutro"), (r"\bm\.", "masculino"), (r"\bf\.", "femenino"), (r"\bn\.", "neutro"),
    (r"\badj\.", "adjetivo"), (r"\badv\.", "adverbio"), (r"\bconj\.", "conjunción"), (r"\bprep\.", "preposición"),
    (r"partíc\.", "partícula"), (r"\bpron\.", "pronombre"), (r"\bdem\.", "demostrativo"), (r"\binterr\.", "interrogativo"),
    (r"\bpers\.", "personal"), (r"\brel\.", "relativo"), (r"\bpos\.", "posesivo"), (r"\brefl\.", "reflexivo"),
    (r"\bindef\.", "indefinido"), (r"recípr\.", "recíproco"), (r"\binterj\.", "interjección"), (r"\bgen\.", "genitivo"),
    (r"\bacc\.", "acusativo"), (r"\bdat\.", "dativo"), (r"\bart\.", "artículo"), (r"\bnum\.", "numeral"),
    (r"\binf\.", "infinitivo"),
]


def categoria_es(p: str) -> str:
    p = re.sub(r"\s*\(\d+\)$", "", p).strip()
    if p in CATEGORIAS_HEB:
        return CATEGORIAS_HEB[p]
    for patron, texto in ABREV_GRAMATICA:
        p = re.sub(patron, texto, p)
    return re.sub(r"\s+", " ", p).strip()


def strong_base(code: str) -> str | None:
    """'H0430G', 'A0581', 'H672b', '{H2790B}' -> 'H0430', 'H0581', 'H0672', 'H2790'."""
    m = re.search(r"([HAG])(\d+)", code or "")
    if not m:
        return None
    return ("G" if m.group(1) == "G" else "H") + "%04d" % int(m.group(2))


def sin_marcas(s: str) -> str:
    """Minúsculas, sin tildes, puntos vocálicos hebreos ni acentos griegos (para buscar)."""
    s = unicodedata.normalize("NFD", s.lower())
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = re.sub(r"[֑-ׇ]", "", s)  # puntos y acentos hebreos
    return s.replace("ς", "σ")


def ref_es(cod: str) -> str:
    """'06602000300012' -> 'Ap 20:3'."""
    b, c, v = int(cod[0:3]), int(cod[3:6]), int(cod[6:9])
    return f"{ABREV[b - 1]} {c}:{v}" if 1 <= b <= 66 else cod


def limpiar(s: str) -> str:
    s = re.sub(r"\{L:([^<}]*)(<[^>]*>)?\}", r"\1", s)  # enlaces a otras palabras
    s = re.sub(r"\{S:(\d{9,})\}", lambda m: ref_es(m.group(1)), s)  # citas bíblicas
    s = re.sub(r"\{[NAD]:[^}]*\}", "", s)  # llamadas a notas, abreviaturas y dominios
    s = s.replace("|i", "").replace("|U", "")
    s = re.sub(r"\s+", " ", s).strip()
    return re.sub(r"\s+([,;.:])", r"\1", s)


# Versificación ---------------------------------------------------------------------------------

_CAB = re.compile(r"^([1-3][A-Z][a-z]|[A-Z][a-z]{2})\.(\d+)\.(\d+)(?:\((\d+)(?:\.(\d+))?\))?")


def leer_versificacion(lineas) -> dict[tuple, tuple]:
    """Mapa de referencia hebrea (libro, cap, vers) -> referencia inglesa, de TAHOT."""
    mapa = {}
    for ln in lineas:
        m = _CAB.match(ln)
        if not m or m.group(1) not in o.STEP_TO_USFM or not m.group(4):
            continue
        libro = o.STEP_TO_USFM[m.group(1)]
        c, v = int(m.group(2)), int(m.group(3))
        hc, hv = (int(m.group(4)), int(m.group(5))) if m.group(5) else (c, int(m.group(4)))
        mapa.setdefault((libro, hc, hv), (libro, c, v))
    return mapa


def refs_ubs(codigos, mapa) -> list[tuple]:
    out, vistos = [], set()
    for cod in codigos or []:
        cod = re.sub(r"\{.*", "", cod)
        if len(cod) < 9 or not cod[:9].isdigit():
            continue
        b, c, v = int(cod[0:3]), int(cod[3:6]), int(cod[6:9])
        if not 1 <= b <= 66:
            continue
        ref = mapa.get((USFM[b - 1], c, v), (USFM[b - 1], c, v))
        if ref not in vistos:
            vistos.add(ref)
            out.append(ref)
    return out


def texto_refs(refs) -> str:
    return ";".join(f"{b} {c}:{v}" for b, c, v in refs)


# Lectura de las fuentes ------------------------------------------------------------------------


def leer_ubs(entradas: list, idioma_base: str, mapa: dict):
    """Devuelve una lista de entradas normalizadas."""
    out = []
    for e in entradas:
        strongs = []
        for c in e.get("StrongCodes") or []:
            b = strong_base(c)
            if b and b not in strongs:
                strongs.append(b)
        if not strongs:
            continue
        categorias, relacionadas, acepciones = [], [], []
        for bf in e.get("BaseForms") or []:
            for p in bf.get("PartsOfSpeech") or []:
                p = categoria_es(p)
                if p and p not in categorias:
                    categorias.append(p)
            for r in bf.get("RelatedLemmas") or []:
                if r.get("Word") and r["Word"] not in relacionadas:
                    relacionadas.append(r["Word"])
            for m in bf.get("LEXMeanings") or []:
                dominio = ", ".join(d["Domain"] for d in (m.get("LEXDomains") or []) if d.get("Domain"))
                sub = ", ".join(d["Domain"] for d in (m.get("LEXSubDomains") or []) if d.get("Domain"))
                if sub:
                    dominio = f"{dominio}: {sub}" if dominio else sub
                for s in m.get("LEXSenses") or []:
                    if s.get("LanguageCode") != "es":
                        continue
                    definicion = limpiar(s.get("DefinitionShort") or "")
                    larga = limpiar(s.get("DefinitionLong") or "")
                    if larga and larga not in definicion:
                        definicion = f"{definicion}\n{larga}".strip()
                    definicion = re.sub(r"^=\s*", "", definicion)
                    glosas = [g.strip() for g in s.get("Glosses") or [] if g.strip()]
                    if not definicion and not glosas:
                        continue
                    acepciones.append({
                        "dominio": dominio,
                        "definicion": definicion,
                        "glosas": glosas,
                        "refs": refs_ubs(m.get("LEXReferences"), mapa),
                        "ia": 1 if s.get("HumanCheckRecommended") else 0,
                    })
        if not acepciones:
            continue
        aram = bool(e.get("HasAramaic"))
        out.append({
            "strongs": strongs,
            "lema": e.get("Lemma", ""),
            "idioma": idioma_base if idioma_base == "griego" else ("hebreo y arameo" if aram else "hebreo"),
            "categoria": ", ".join(categorias),
            "relacionadas": relacionadas,
            "acepciones": acepciones,
            "fuente": "UBS",
        })
    return out


def leer_lexico_step(lineas) -> dict[str, dict]:
    """Primer renglón de TBESH/TBESG por número Strong: lema, transliteración, categoría y glosa."""
    out = {}
    for ln in lineas:
        c = ln.rstrip("\n").split("\t")
        if len(c) < 8 or not re.match(r"^[HG]\d+[A-Za-z]?$", c[0]):
            continue
        b = strong_base(c[0])
        if b in out:
            continue
        morf = c[5].strip()
        idioma = "arameo" if morf.startswith("A:") else ("griego" if b.startswith("G") else "hebreo")
        cat = morf.split(":", 1)[-1].split("-")[0] if ":" in morf else ""
        out[b] = {"lema": c[3].strip(), "xlit": c[4].strip(), "idioma": idioma,
                  "categoria": CATEGORIAS_STEP.get(cat, ""), "glosa_en": c[6].strip()}
    return out


def leer_tsv(path: Path) -> list[list[str]]:
    filas = []
    for ln in path.read_text(encoding="utf-8").splitlines():
        if ln.strip() and not ln.startswith("#"):
            filas.append(ln.split("\t"))
    return filas


def apariciones(tagged) -> tuple[dict, dict]:
    """De las palabras de original.py: versículos (sin repetir) y número de veces por Strong."""
    versos: dict[str, list] = {}
    veces: dict[str, int] = {}
    for (libro, c, v), filas in tagged:
        for fila in filas:
            b = strong_base(fila[4])
            if not b or b.startswith("H9"):  # prefijos y sufijos gramaticales de STEPBible
                continue
            veces[b] = veces.get(b, 0) + 1
            lst = versos.setdefault(b, [])
            if not lst or lst[-1] != (libro, c, v):
                lst.append((libro, c, v))
    return versos, veces


# Paquete ---------------------------------------------------------------------------------------

SCHEMA = """
CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE entradas (
    id INTEGER PRIMARY KEY, lema TEXT NOT NULL, xlit TEXT NOT NULL, idioma TEXT NOT NULL,
    categoria TEXT NOT NULL, glosas TEXT NOT NULL, relacionadas TEXT NOT NULL,
    fuente TEXT NOT NULL, buscar TEXT NOT NULL
);
CREATE TABLE strongs (strong TEXT NOT NULL, entrada INTEGER NOT NULL, PRIMARY KEY (strong, entrada));
CREATE TABLE acepciones (
    entrada INTEGER NOT NULL, n INTEGER NOT NULL, dominio TEXT NOT NULL, definicion TEXT NOT NULL,
    glosas TEXT NOT NULL, refs TEXT NOT NULL, ia INTEGER NOT NULL
);
CREATE TABLE apariciones (strong TEXT PRIMARY KEY, veces INTEGER NOT NULL, refs TEXT NOT NULL);
CREATE TABLE rdr (strong TEXT PRIMARY KEY, nota TEXT NOT NULL);
"""


def construir(out: Path, ubs: list, step: dict, complementos, rdr, versos: dict, veces: dict) -> dict:
    if out.exists():
        out.unlink()
    db = sqlite3.connect(out)
    db.executescript(SCHEMA)
    cubiertos = set()
    entradas = list(ubs)
    for e in ubs:
        cubiertos.update(e["strongs"])
    for fila in complementos:
        strong, glosas, definicion = fila[0], fila[1], fila[2]
        if strong in cubiertos:
            continue
        info = step.get(strong, {})
        entradas.append({
            "strongs": [strong], "lema": info.get("lema", ""), "idioma": info.get("idioma", ""),
            "categoria": info.get("categoria", ""), "relacionadas": [],
            "acepciones": [{"dominio": "", "definicion": definicion,
                            "glosas": [g.strip() for g in glosas.split(";") if g.strip()], "refs": [], "ia": 0}],
            "fuente": "MyBible",
        })
        cubiertos.add(strong)
    sin_espanol = sorted(s for s in versos if s not in cubiertos)
    for i, e in enumerate(entradas, 1):
        info = step.get(e["strongs"][0], {})
        lema = e["lema"] or info.get("lema", "")
        xlit = info.get("xlit", "")
        if e["idioma"] == "hebreo" and info.get("idioma") == "arameo":
            e["idioma"] = "arameo"
        glosas = []
        for a in e["acepciones"]:
            for g in a["glosas"]:
                if g not in glosas:
                    glosas.append(g)
        xl = re.sub(r"[.'ʼ’]", "", sin_marcas(xlit))
        # Variante a la española (jesed, jaris) para quien busca como se pronuncia.
        xl_es = xl.replace("ch", "j").replace("kh", "j")
        buscar = " ".join([*e["strongs"], sin_marcas(lema), xl, xl_es if xl_es != xl else "", sin_marcas(" ".join(glosas))])
        db.execute("INSERT INTO entradas VALUES (?,?,?,?,?,?,?,?,?)",
                   (i, lema, xlit, e["idioma"], e["categoria"], ", ".join(glosas[:12]),
                    ", ".join(e["relacionadas"]), e["fuente"], buscar))
        db.executemany("INSERT OR IGNORE INTO strongs VALUES (?,?)", [(s, i) for s in e["strongs"]])
        db.executemany("INSERT INTO acepciones VALUES (?,?,?,?,?,?,?)", [
            (i, n, a["dominio"], a["definicion"], ", ".join(a["glosas"]), texto_refs(a["refs"]), a["ia"])
            for n, a in enumerate(e["acepciones"], 1)
        ])
    db.executemany("INSERT INTO apariciones VALUES (?,?,?)",
                   [(s, veces.get(s, 0), texto_refs(r)) for s, r in sorted(versos.items())])
    db.executemany("INSERT OR REPLACE INTO rdr VALUES (?,?)", [(f[0], f[1]) for f in rdr])
    db.execute("CREATE INDEX strongs_entrada ON strongs(entrada)")
    db.execute("CREATE INDEX acepciones_entrada ON acepciones(entrada, n)")
    n_heb = db.execute("SELECT COUNT(DISTINCT strong) FROM strongs WHERE strong LIKE 'H%'").fetchone()[0]
    n_gr = db.execute("SELECT COUNT(DISTINCT strong) FROM strongs WHERE strong LIKE 'G%'").fetchone()[0]
    stats = {"entradas": len(entradas), "strong_hebreo": n_heb, "strong_griego": n_gr,
             "acepciones": db.execute("SELECT COUNT(*) FROM acepciones").fetchone()[0],
             "sin_espanol": len(sin_espanol)}
    db.executemany("INSERT INTO meta VALUES (?, ?)", [
        ("kind", "diccionario"),
        ("schema_version", "1"),
        ("source", "UBS Dictionary of Biblical Hebrew y UBS Dictionary of the Greek New Testament, en español "
                   "(© Sociedades Bíblicas Unidas); STEPBible.org (Tyndale House); entradas propias de MyBible"),
        ("license", "CC BY-SA 4.0"),
        ("credit", "Diccionario: Sociedades Bíblicas Unidas (UBS Dictionary of Biblical Hebrew, adaptado del "
                   "Semantic Dictionary of Biblical Hebrew, y UBS Dictionary of the Greek New Testament, adaptado del "
                   "léxico de Louw y Nida), licencia CC BY-SA 4.0. Versículos y transliteración: STEPBible.org, CC BY 4.0."),
        *[(k, str(v)) for k, v in stats.items()],
    ])
    db.commit()
    db.execute("VACUUM")
    db.close()
    if sin_espanol:
        print("Palabras sin entrada en español:", " ".join(sin_espanol[:50]), file=sys.stderr)
    return stats


def leer(path: str):
    with open(path, encoding="utf-8-sig") as f:
        yield from f


def main(argv: list[str]) -> int:
    if len(argv) < 6:
        print(__doc__)
        return 2
    out, heb_json, gr_json = Path(argv[0]), argv[1], argv[2]
    resto = argv[3:]
    lex = [a for a in resto if "TBES" in Path(a).name]
    tahot = [a for a in resto if "TAHOT" in Path(a).name]
    tagnt = [a for a in resto if "TAGNT" in Path(a).name]
    mapa = {}
    for f in tahot:
        mapa.update(leer_versificacion(leer(f)))
    ubs = leer_ubs(json.load(open(heb_json, encoding="utf-8-sig")), "hebreo", mapa)
    ubs += leer_ubs(json.load(open(gr_json, encoding="utf-8-sig")), "griego", {})
    step = {}
    for f in lex:
        step.update(leer_lexico_step(leer(f)))
    tagged = []
    for f in tahot:
        tagged += list(o.read_tagged(leer(f), o.parse_hebrew_line, greek=False))
    for f in tagnt:
        tagged += list(o.read_tagged(leer(f), o.parse_greek_line, greek=True))
    versos, veces = apariciones(tagged)
    stats = construir(out, ubs, step, leer_tsv(AQUI / "diccionario_complementos.tsv"),
                      leer_tsv(AQUI / "diccionario_rdr.tsv"), versos, veces)
    print(json.dumps(stats, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
