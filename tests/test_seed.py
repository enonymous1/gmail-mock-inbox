from gmail_mock.labels import rename_plan
from gmail_mock.seed import LABELS, generate
from gmail_mock.store import Store


def test_generate_counts_and_determinism():
    a, b = generate(), generate()
    assert a == b  # same seed -> identical document
    assert len(a["messages"]) == 400
    assert len(a["labels"]) == 42
    assert len(a["filters"]) == 24
    assert a["meta"]["seed"] == 42
    ids = [m["id"] for m in a["messages"]]
    assert len(set(ids)) == 400
    assert a["messages"][0]["id"].startswith("msg-")  # newest first


def test_seed_edge_cases_present():
    doc = generate()
    by_id = {m["id"]: m for m in doc["messages"]}
    assert by_id["msg-0007"]["attachment_size_bytes"] == 28_000_000
    assert by_id["msg-0007"]["has_attachment"]
    assert {
        m["thread_id"] for m in doc["messages"] if m["id"] in {"msg-0010", "msg-0011", "msg-0012"}
    } == {"thread-0008"}
    assert "SPAM" in by_id["msg-0022"]["labels"]
    assert "INBOX" not in by_id["msg-0023"]["labels"]  # archived
    assert by_id["msg-0024"]["labels"] == ["TRASH"]
    # Tutorial-hook messages: the hook query matches 25/26, not 27.
    from gmail_mock.search import search as search_msgs

    hook = "from:(facebookmail.com OR twitter.com) has:unsubscribe -urgent larger:10M"
    hits = {m["id"] for m in search_msgs(doc["messages"], hook)}
    assert {"msg-0025", "msg-0026"} <= hits
    assert "msg-0027" not in hits


def test_five_rename_pairs():
    assert len(rename_plan(LABELS)) == 5


def test_store_security_and_duplicates(tmp_path):
    import json

    doc = generate()
    p = tmp_path / "seed.json"
    p.write_text(json.dumps(doc), encoding="utf-8")
    store = Store(p)
    sec = store.filter_security()
    # Findings stack like gmail-filter-builder: flt-13 forwards AND
    # matches all mail, so it appears twice.
    assert [r["id"] for r in sec["high"]] == ["flt-13", "flt-13", "flt-14"]
    assert any(r["id"] == "flt-15" for r in sec["medium"])
    assert len(store.duplicate_filters()) == 1
    assert "<apps:property" in store.filters_xml()
    assert store.filters_xml().startswith("<?xml")
