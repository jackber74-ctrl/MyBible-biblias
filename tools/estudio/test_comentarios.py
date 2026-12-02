import comentarios as c

CONF = """[MHCC]
DataPath=./modules/comments/zcom/mhcc/
ModDrv=zCom
SourceType=ThML
Lang=en
Description=Matthew Henry's Concise Commentary
DistributionLicense=Public Domain
About=Una línea\\par
 sigue aquí
"""


def test_parse_conf():
    conf = c.parse_conf(CONF)
    assert conf["_id"] == "MHCC"
    assert conf["moddrv"] == "zCom"
    assert c.is_commentary(conf) and c.is_public_domain(conf)
    assert conf["about"].endswith("sigue aquí")


def test_not_public_domain():
    assert not c.is_public_domain({"distributionlicense": "Copyrighted; Permission to distribute granted to CrossWire"})


def test_to_text_strips_markup_and_keeps_paragraphs():
    raw = '<p>In the <scripRef passage="Gen 1:1">beginning</scripRef> God&apos;s work.</p><p>Second  <note>nota</note>part.<br/>Line</p>'
    assert c.to_text(raw) == "In the beginning God's work.\n\nSecond part.\nLine"


def test_group_linked_entries():
    verses = [(1, "A"), (2, "A"), (3, ""), (4, "B"), (5, "B"), (6, "A")]
    assert c.group_entries(verses) == [(1, 2, "A"), (4, 5, "B"), (6, 6, "A")]
