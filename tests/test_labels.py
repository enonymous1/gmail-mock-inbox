from gmail_mock.labels import apply_rename, canonical_name, normalize, rename_plan, verify


def test_normalize_folds_spelling():
    assert normalize("Lowe's") == normalize("Lowes") == "lowes"
    assert normalize("Home Depot") == normalize("Homedepot") == "homedepot"
    assert normalize("Best Buy") == "bestbuy"


def test_verify_finds_pairs():
    rep = verify(["Home Depot", "Homedepot", "Amazon"])
    assert rep["normalized_only"] == 1
    assert rep["total"] == 3


def test_rename_plan_picks_canonical():
    plan = rename_plan(["Home Depot", "Homedepot", "Lowes", "Lowe's"])
    assert {p["from"]: p["to"] for p in plan} == {
        "Homedepot": "Home Depot", "Lowes": "Lowe's"}
    assert canonical_name(["Homedepot", "Home Depot"]) == "Home Depot"


def test_apply_rename_dedupes():
    msgs = [{"labels": ["INBOX", "Homedepot"]}, {"labels": ["INBOX", "Home Depot"]}]
    assert apply_rename(msgs, rename_plan(["Home Depot", "Homedepot"])) == 1
    assert msgs[0]["labels"] == ["INBOX", "Home Depot"]
    assert msgs[1]["labels"] == ["INBOX", "Home Depot"]
