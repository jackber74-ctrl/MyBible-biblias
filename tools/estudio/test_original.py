import sqlite3

import original as o

HEB = [
    "Gen.1.1#01=L\tבְּ/רֵאשִׁ֖ית\tbe./re.Shit\tin/ beginning\tH9003/{H7225G}\tHR/Ncfsa\t\t\tH7225G\n",
    "Gen.1.1#02=L\tבָּרָ֣א\tba.Ra'\the created\t{H1254A}\tHVqp3ms\t\t\tH1254A\n",
    "Gen.1.1#02=K\tבָּרָא\tba.Ra'\the created\t{H1254A}\tHVqp3ms\t\t\tH1254A\n",
    "1Sa.1.1#01=L\tוַֽ/יְהִי֩\tva/y.hi\tand/ he was\tH9001/{H1961}\tHc/Vqw3ms\n",
    "Gen.31.55(32.1)#01=L\tוַ/יַּשְׁכֵּ֨ם\tva/i.yash.Kem\tand/ he rose early\tH9001/{H7925}\tHc/Vhw3ms\n",
    "# Gen.1.1\tcomentario\tno\tes\tuna\tpalabra\n",
]

GRK = [
    "Act.8.37#01=K\tεἶπε (eipe)\tsaid\tG2036=V-2AAI-3S\tλέγω=to say\tTR+Byz\t\t\tdijo\n",
    "Jhn.3.16#02=NKO\tγὰρ (gar)\tfor\tG1063=CONJ\tγάρ=for\tNA28\t\t\tporque\n",
    "Jhn.3.16#01=NKO\tοὕτως (houtōs)\tThus\tG3779=ADV\tοὕτω=thus\tNA28\t\t\tAsí\n",
    "Jhn.3.16#03=K\tἐκεῖνος (ekeinos)\tthat\tG1565=D-NSM\tἐκεῖνος=that\tTR\t\t\taquel\n",
]

LEX = [
    "eStrong#\tdStrong\tuStrong\tHebrew\tTransliteration\tMorph\tGloss\tMeaning\n",
    "H7225\tH7225G =\tH7225G\tרֵאשִׁית\tre.shit\tH:N-F\tfirst: beginning\t: beginning<br>1) first<BR>2) chief\n",
    "H7225\tH7225H = a Meaning of\tH7225G\tרֵאשִׁית\tre.shit\tH:N-F\tfirst: best\t: best\n",
]


def test_hebrew_follows_leningrad_and_english_versification():
    verses = dict(o.read_tagged(HEB, o.parse_hebrew_line, greek=False))
    assert [r[0] for r in verses[("GEN", 1, 1)]] == ["בְּרֵאשִׁ֖ית", "בָּרָ֣א"]
    assert verses[("GEN", 1, 1)][0][1:5] == ("be.re.Shit", "in beginning", "", "H7225G")
    assert ("GEN", 31, 55) in verses
    assert ("1SA", 1, 1) in verses


def test_greek_prefers_critical_text_with_tr_fallback():
    verses = dict(o.read_tagged(GRK, o.parse_greek_line, greek=True))
    assert [r[0] for r in verses[("JHN", 3, 16)]] == ["οὕτως", "γὰρ"]
    assert verses[("JHN", 3, 16)][0] == ("οὕτως", "houtōs", "Thus", "Así", "G3779", "ADV")
    assert verses[("ACT", 8, 37)][0][0] == "εἶπε"


def test_lexicon_uses_dstrong_and_cleans_html(tmp_path):
    lex = o.read_lexicon(LEX)
    assert set(lex) == {"H7225G", "H7225H"}
    assert lex["H7225G"][3] == ": beginning\n1) first\n2) chief"
    out = tmp_path / "o.sqlite"
    assert o.build(out, lex, o.read_tagged(HEB, o.parse_hebrew_line, greek=False)) == 3
    db = sqlite3.connect(out)
    assert db.execute("SELECT gloss FROM lexicon WHERE id='H7225G'").fetchone() == ("first: beginning",)
    assert dict(db.execute("SELECT key, value FROM meta"))["kind"] == "original"
