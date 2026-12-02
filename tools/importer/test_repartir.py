import repartir as r


def test_assign_splits_and_sets_urls():
    catalog = [{"id": f"v{i:02}", "file": f"v{i:02}.sqlite"} for i in range(5)]
    groups = r.assign(catalog, "o/r", 2)
    assert groups == {"biblias-1": ["v00.sqlite", "v01.sqlite"], "biblias-2": ["v02.sqlite", "v03.sqlite"],
                      "biblias-3": ["v04.sqlite"]}
    assert catalog[4]["url"] == "https://github.com/o/r/releases/download/biblias-3/v04.sqlite"
