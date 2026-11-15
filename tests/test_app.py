import pytest

from gmail_mock.app import create_app
from gmail_mock.seed import generate
from gmail_mock.store import Store


@pytest.fixture()
def client(tmp_path, monkeypatch):
    # Write a fresh deterministic seed to a temp file so tests never
    # depend on the committed data/seed.json existing yet.
    import copy, json
    doc = generate()
    p = tmp_path / "seed.json"
    p.write_text(json.dumps(doc), encoding="utf-8")
    app = create_app(Store(p))
    app.config["TESTING"] = True
    return app.test_client()


def test_inbox_lists_and_searches(client):
    assert client.get("/inbox").status_code == 200
    r = client.get("/inbox", query_string={"q": "has:attachment larger:5M"})
    assert r.status_code == 200
    assert b"msg-0007" in r.data or b"contract" in r.data.lower()
    r = client.get("/inbox", query_string={"q": "from:amazon.example.com"})
    assert r.status_code == 200
    assert client.get("/inbox", query_string={"label": "Home Depot"}).status_code == 200


def test_message_and_actions(client):
    assert client.get("/message/msg-0001").status_code == 200
    assert client.get("/message/msg-9999").status_code == 404
    assert client.post("/message/msg-0001/archive", follow_redirects=True).status_code == 200
    # Archived: no longer matches in:inbox via the API.
    r = client.get("/api/search", query_string={"q": "in:inbox"})
    assert r.status_code == 200
    assert all("INBOX" in m["labels"] for m in r.get_json()["results"])
    assert all(m["id"] != "msg-0001" for m in r.get_json()["results"])


def test_labels_and_filters_pages(client):
    assert client.get("/labels").status_code == 200
    assert b"Homedepot" in client.get("/labels").data
    assert client.get("/filters").status_code == 200
    assert b"flt-13" in client.get("/filters").data
    r = client.get("/filters/export")
    assert r.status_code == 200
    assert b"mailFilters" in r.data or b"<feed" in r.data
    assert client.post("/labels/apply-rename").status_code == 200


def test_api_search(client):
    r = client.get("/api/search", query_string={"q": "label:Amazon"})
    assert r.status_code == 200
    assert r.get_json()["count"] > 0
