import sqlite3

import referencias as r

SAMPLE = [
    "From Verse\tTo Verse\tVotes\t#www.openbible.info CC-BY 2026-01-01\n",
    "Gen.1.1\tProv.8.22-Prov.8.30\t59\n",
    "Gen.1.1\tJohn.1.1-John.1.3\t300\n",
    "Gen.1.1\tHeb.11.3\t-2\n",
    "Ps.23.1\tJohn.10.11\t120\n",
    "Rev.22.21\tJude.1.25-Rev.1.1\t3\n",
    "Bad.1.1\tGen.1.1\t5\n",
]


def test_parse_range_and_single():
    assert r.parse_line(SAMPLE[1]) == ("GEN", 1, 1, "PRO", 8, 22, 8, 30, 59)
    assert r.parse_line(SAMPLE[4]) == ("PSA", 23, 1, "JHN", 10, 11, 10, 11, 120)


def test_skips_header_negative_and_unknown():
    assert r.parse_line(SAMPLE[0]) is None
    assert r.parse_line(SAMPLE[3]) is None
    assert r.parse_line(SAMPLE[6]) is None


def test_cross_book_range_keeps_start():
    assert r.parse_line(SAMPLE[5]) == ("REV", 22, 21, "JUD", 1, 25, 1, 25, 3)


def test_build_orders_by_votes(tmp_path):
    out = tmp_path / "x.sqlite"
    assert r.build(SAMPLE, out) == 4
    db = sqlite3.connect(out)
    rows = db.execute("SELECT to_book, votes FROM xref WHERE book='GEN' AND chapter=1 AND verse=1 ORDER BY rowid").fetchall()
    assert rows == [("JHN", 300), ("PRO", 59)]
    assert dict(db.execute("SELECT key, value FROM meta"))["kind"] == "referencias"
