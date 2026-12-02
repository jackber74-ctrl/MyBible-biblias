import sqlite3

import strong as s

GEN11 = ('<w lemma="strong:H07225" morph="x">In the beginning</w> <w lemma="strong:H0430">God</w> '
         '<w lemma="strong:H0853 strong:H01254" morph="y">created</w> <w lemma="strong:H0853">the heaven</w>'
         '<note type="study">nota</note>, and <transChange type="added">the</transChange> earth.')


def test_split_words():
    words = s.split_words(GEN11)
    assert words[0] == ("In the beginning", "H7225")
    assert words[2] == ("created", "H853 H1254")
    assert ("God", "H430") in words
    assert words[-1] == (", and the earth.", "")
    assert all("nota" not in w for w, _ in words)


def test_load_dictionary():
    js = '/* c */\nvar d = {"H1":{"lemma":"אָב","xlit":"ʼâb","strongs_def":"father"}};\nmodule.exports = d;'
    assert s.load_dictionary(js)["H1"]["strongs_def"] == "father"


def test_write_package(tmp_path):
    out = tmp_path / "o.sqlite"
    n = s.write_package(out, [("GEN", 1, 1, GEN11)], {"H7225": {"lemma": "רֵאשִׁית", "strongs_def": "the first"}})
    assert n == 1
    db = sqlite3.connect(out)
    assert db.execute("SELECT word FROM words WHERE pos = 0").fetchone() == ("In the beginning",)
    assert db.execute("SELECT definition FROM lexicon WHERE id = 'H7225'").fetchone() == ("the first",)
