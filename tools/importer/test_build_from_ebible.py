import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import build_from_ebible as b  # noqa: E402

CSV = '''"languageCode","translationId","title","Redistributable","Copyright","downloadable"
"spa","spaRV1909","Reina Valera 1909","True","public domain","True"
"spa","spaLBLA","La Biblia de las Américas","False","Copyright © Lockman","True"
"eng","engwebp","World English Bible","True","public domain","True"
"spa","spavbl","Versión Biblia Libre","True","Copyright © 2025 Jonathan Gallagher","True"
'''


def test_select_only_free_by_language():
    rows = b.read_catalog(CSV)
    ids = [r["translationId"] for r in b.select(rows, {"spa"}, set())]
    assert ids == ["spaRV1909", "spavbl"]  # LBLA queda fuera: tiene copyright


def test_select_by_id_still_requires_free():
    rows = b.read_catalog(CSV)
    assert [r["translationId"] for r in b.select(rows, set(), {"spaLBLA", "engwebp"})] == ["engwebp"]


def test_derivatives_only_for_public_domain():
    rows = {r["translationId"]: r for r in b.read_catalog(CSV)}
    assert b.derivatives_allowed(rows["spaRV1909"])
    assert not b.derivatives_allowed(rows["spavbl"])
