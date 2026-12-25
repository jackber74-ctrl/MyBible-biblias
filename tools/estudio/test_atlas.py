import sqlite3

import atlas

ES = {"spa": {"preferred_label": "Belén", "descriptions": [{"description": "Aldea de Judá."}]}}


def entity(eid, kind, **more):
    return {"id": eid, "primary_id": eid, "type": kind, "localizations": ES, **more}


def construir(tmp_path, routes=()):
    entities = {e["id"]: e for e in [
        entity("person:David", "person", gender="male", father="person:Jesse", references=["09016012"],
               related_places={"birth_place": ["place:Ephrath"]},
               alternate_sources={"aquifer": ["5|David|TyndaleBibleDictionary"]}),
        entity("person:Jesse", "person", offspring=["person:David", "person:Nadie"], references=["08004017"]),
        entity("person:Nadie", "person", references=[]),
        entity("place:Bethlehem", "place", references=["40002001"], place_types={"acai": ["city"]},
               alternate_sources={"obi": ["a1"]}),
        {**entity("place:Ephrath", "place", references=["01035019", "33005001"]), "primary_id": "place:Bethlehem"},
    ]}
    out = tmp_path / "atlas.sqlite"
    base = {"region": [0, 0, 1, 1], "land": [[[1, 2], [3.5, 4]]], "lakes": [], "rivers": []}
    atlas.build(entities, {"a1": (31.7, 35.2, 1, "Bethlehem")}, {("MIC", 5, 1): ("MIC", 5, 2)}, {"5": "Belén"},
                list(routes), base, out)
    return sqlite3.connect(out)


def test_une_los_nombres_de_un_mismo_lugar_y_cambia_la_numeracion(tmp_path):
    db = construir(tmp_path)
    assert db.execute("SELECT book, chapter, verse FROM refs JOIN entities e ON e.id = entity "
                      "WHERE slug = 'place:Bethlehem'").fetchall() == [("GEN", 35, 19), ("MIC", 5, 2), ("MAT", 2, 1)]


def test_familia_lugar_de_nacimiento_y_articulo(tmp_path):
    db = construir(tmp_path)
    lazos = db.execute("SELECT a.slug, rel, b.slug FROM links JOIN entities a ON a.id = entity "
                       "JOIN entities b ON b.id = other ORDER BY 1, 2").fetchall()
    assert lazos == [("person:David", "birth", "place:Bethlehem"), ("person:David", "father", "person:Jesse"),
                     ("person:Jesse", "child", "person:David")]
    assert db.execute("SELECT topic FROM entities WHERE slug = 'person:David'").fetchone() == ("Belén",)


def test_ubicacion_y_mapa(tmp_path):
    db = construir(tmp_path)
    assert db.execute("SELECT lat, lon, safe, type FROM entities WHERE kind = 'place'").fetchall() == [
        (31.7, 35.2, 1, "city")]
    assert db.execute("SELECT * FROM shapes").fetchall() == [("land", "1000 2000 3500 4000")]


def test_viajes_del_archivo():
    routes = atlas.read_routes(atlas.HERE / "rutas.tsv")
    known = atlas.read_locations(atlas.HERE / "ubicaciones.tsv")
    assert [r["id"] for r in routes] == ["abraham", "exodo", "jesus", "pablo1", "pablo2", "pablo3", "roma"]
    assert all(s[0] in known for r in routes for s in r["stops"])


def test_elige_el_articulo_que_corresponde():
    assert atlas.best_topic(["Pedro, Primera Letra de", "Pedro, el Apóstol"], "Pedro") == "Pedro, el Apóstol"
    assert atlas.best_topic(["Egipto, Arroyo de", "Egipto, egipcios"], "Egipto") == "Egipto, egipcios"
    assert atlas.best_topic(["Juan (Persona)", "Juan el Bautista"], "Juan (el Bautista)") == "Juan el Bautista"
    assert atlas.best_topic(["Asna"], "Asena (Josué 15:33)") == "Asna"
    assert atlas.best_topic(["Hierro"], "Irón") is None
