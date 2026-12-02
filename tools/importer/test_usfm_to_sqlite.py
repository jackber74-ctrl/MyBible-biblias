import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import usfm_to_sqlite as m  # noqa: E402

JHN = r"""\id JHN Ejemplo
\h Juan
\toc1 Evangelio según San Juan
\c 3
\s1 Jesús y Nicodemo
\p
\v 16 Porque de tal manera amó Dios al mundo,\f + \fr 3:16 \ft Nota de prueba.\f* que ha dado á su \w Hijo|strong="G5207"\w* unigénito,
\q1 para que todo aquel que en él cree, no se pierda,
\v 17 Porque no envió Dios á su Hijo al mundo \x - \xo 3:17 \xt Lc 9:56\x*para que condene al mundo. \v 18 El que en él cree, no es condenado.
"""


def test_parse_cleans_notes_and_markers():
    b = m.parse_usfm(JHN)
    assert b.code == "JHN" and b.name == "Juan"
    assert [(c, v) for c, v, _ in b.verses] == [(3, 16), (3, 17), (3, 18)]
    t16 = b.verses[0][2]
    assert "Nota de prueba" not in t16 and "strong" not in t16 and "\\" not in t16
    assert t16.endswith("no se pierda,") and "su Hijo unigénito" in t16
    assert "Lc 9:56" not in b.verses[1][2]
    assert b.headings == [(3, 16, "Jesús y Nicodemo")]


def books(codes):
    return {c for c in codes}


def test_detect_canon():
    prot = set(m.PROTESTANT_OT + m.NT)
    assert m.detect_canon(prot) == "protestante"
    assert m.detect_canon(prot | set(m.CATHOLIC_DC)) == "catolica"
    assert m.detect_canon(prot | set(m.CATHOLIC_DC) | {"3MA", "MAN"}) == "ortodoxa"
    assert m.detect_canon(prot | {"TOB"}) == "con_deuterocanonicos_parcial"
    assert m.detect_canon(set(m.NT)) == "nt"
    assert m.detect_canon({"GEN", "MAT"}) == "parcial"


def test_build_package_and_search(tmp_path):
    b = m.parse_usfm(JHN)
    out = tmp_path / "x.sqlite"
    meta = m.build_package([b], out, {"id": "t", "name": "Prueba", "language": "es", "license": "Dominio público"})
    assert meta["canon"] == "nt" and meta["verses"] == 3
    con = sqlite3.connect(out)
    # La búsqueda ignora tildes: "unigenito" encuentra "unigénito".
    rows = con.execute(
        "SELECT v.chapter, v.verse FROM verses_fts f JOIN verses v ON v.id = f.rowid WHERE verses_fts MATCH 'unigenito'"
    ).fetchall()
    assert rows == [(3, 16)]
    assert con.execute("SELECT value FROM meta WHERE key='license'").fetchone()[0] == "Dominio público"
