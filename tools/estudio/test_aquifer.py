import json
import sqlite3

import aquifer as a
import pytest


def article(cid, title, content, start, end, **extra):
    return {
        "content_id": cid, "title": title, "media_type": "Text", "language": "spa", "content": content,
        "associations": {"passage": [{"start_ref_usfm": start, "end_ref_usfm": end}]}, **extra,
    }


@pytest.fixture
def resource(tmp_path):
    def make(files, license_name="CC BY-SA 4.0", article_metadata=None):
        folder = tmp_path / "spa"
        (folder / "json").mkdir(parents=True)
        meta = {
            "resource_metadata": {"license_info": {"licenses": [{"eng": {"name": license_name}}]}},
            "article_metadata": article_metadata or {},
        }
        (folder / "metadata.json").write_text(json.dumps(meta), "utf-8")
        for name, data in files.items():
            (folder / "json" / name).write_text(json.dumps(data), "utf-8")
        return folder

    return make


def test_parse_ref():
    assert a.parse_ref("GEN 1:3", None) == ("GEN", 1, 3)
    assert a.parse_ref("1JN 2", None) == ("1JN", 2, 0)
    assert a.parse_ref(None, "40005003") == ("MAT", 5, 3)
    assert a.parse_ref("TOB 1:1", "99001001") is None


def test_by_chapter():
    assert a.by_chapter(("GEN", 1, 1, "GEN", 1, 5)) == [("GEN", 1, 1, 5)]
    assert a.by_chapter(("GEN", 1, 1, "GEN", 2, 3)) == [("GEN", 1, 1, 999), ("GEN", 2, 1, 3)]
    # La introducción al libro solo sale en el primer capítulo.
    assert a.by_chapter(("GEN", 1, 1, "GEN", 50, 26)) == [("GEN", 1, 1, 999)]


def test_notes(resource, tmp_path):
    folder = resource({
        "01.content.json": [
            article(1, "Génesis 1:1", "<p>En el <b>principio</b>.</p>", "GEN 1:1", "GEN 1:1"),
            article(2, "La creación", "<p>Todo.</p>", "GEN 1:1", "GEN 2:3"),
            article(3, "Mapa", "x", "GEN 1:1", "GEN 1:1", media_type="Image"),
        ],
        "40.content.json": [{"content_id": 4, "title": "Mateo 1:1", "content": "<p>Hijo.</p>", "index_reference": "40001001"}],
    })
    r = a.convert_notes(folder, tmp_path / "out")
    assert r["rows"] == 4
    db = sqlite3.connect(tmp_path / "out" / "comentario-AquiferNotasEs.sqlite")
    meta = dict(db.execute("SELECT key, value FROM meta"))
    assert (meta["kind"], meta["language"]) == ("comentario", "es")
    assert "Tyndale" in meta["source"]
    rows = db.execute("SELECT * FROM entries").fetchall()
    assert ("GEN", 1, 1, 1, "En el principio.") in rows
    assert ("GEN", 2, 1, 3, "La creación\n\nTodo.") in rows
    assert ("MAT", 1, 1, 1, "Hijo.") in rows


def test_topics(resource, tmp_path):
    title = {"10": {"localizations": {"spa": {"content_id": "11", "language": "spa", "title": "Éfeso"}}}}
    folder = resource(
        {"000001.content.json": [article(11, "", "<h1>Éfeso</h1><p>Ciudad.</p>", "ACT 19:1", "ACT 19:41")]},
        article_metadata=title,
    )
    a.convert_topics(folder, tmp_path / "out")
    db = sqlite3.connect(tmp_path / "out" / "temas.sqlite")
    assert db.execute("SELECT title, norm FROM topics").fetchall() == [("Éfeso", "efeso")]
    assert "Ciudad." in db.execute("SELECT text FROM topics").fetchone()[0]
    assert db.execute("SELECT * FROM refs").fetchall() == [(1, "ACT", 19, 1, 41)]


def test_rejects_other_licenses(resource, tmp_path):
    with pytest.raises(SystemExit):
        a.convert_notes(resource({}, license_name="Copyrighted"), tmp_path / "out")


def test_split_heading():
    assert a.split_heading("Aarón", "AARÓN*\nHermano de Moisés.") == ("Aarón", "Hermano de Moisés.")
    assert a.split_heading("Aaron’s Rod", "VARA DE AARÓN*\nEra…") == ("Vara de Aarón", "Era…")
    assert a.split_heading("Ab", "Un mes.\nOtro.") == ("Ab", "Un mes.\nOtro.")
    assert a.split_heading("Ab", "Un mes.") == ("Ab", "Un mes.")
