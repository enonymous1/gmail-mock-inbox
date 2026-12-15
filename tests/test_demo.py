"""Regression, standards-guard, and product-expansion tests (v0.3.0)."""

import io
import json
import re
from pathlib import Path

import pytest

from gmail_mock import __version__
from gmail_mock.app import create_app, human_date, human_size
from gmail_mock.seed import generate
from gmail_mock.store import Store, parse_filters_xml

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "src" / "gmail_mock" / "static"
TEMPLATES = ROOT / "src" / "gmail_mock" / "templates"


@pytest.fixture()
def store(tmp_path):
    path = tmp_path / "seed.json"
    path.write_text(json.dumps(generate()), encoding="utf-8")
    return Store(path)


@pytest.fixture()
def client(store):
    app = create_app(store)
    app.config["TESTING"] = True
    return app.test_client()


# -- the three audit bugs -------------------------------------------------


def test_reset_restores_labels_and_filters_exactly(store):
    assert store.label_verify()["total"] == 42
    assert store.label_verify()["normalized_only"] == 5
    store.apply_rename()
    store.add_filter({"name": "x", "criteria": {"from": "a@b.c"}, "actions": {}})
    store.compose("a@b.c", "hi", "body")
    store.reset()
    assert store.label_verify()["total"] == 42
    assert store.label_verify()["normalized_only"] == 5
    assert len(store.filters) == 24
    assert len(store.messages) == 400
    assert store.counts()["sent"] == 0


def test_size_filter_xml_is_gmail_valid(store):
    xml = store.filters_xml()
    assert 'name="size" value="5"' in xml
    assert 'name="sizeOperator" value="s_sl"' in xml
    assert 'name="sizeUnit" value="s_smb"' in xml
    assert 'value="5M"' not in xml
    assert 'value="larger"' not in xml
    # And it round-trips through the importer.
    parsed = parse_filters_xml(xml)
    assert len(parsed) == 24
    sized = [f for f in parsed if f["criteria"].get("size")]
    assert sized and all(f["criteria"]["sizeUnit"] == "s_smb" for f in sized)


def test_bad_page_param_does_not_500(client):
    assert client.get("/inbox", query_string={"page": "abc"}).status_code == 200
    r = client.get("/inbox", query_string={"page": "999"})
    assert r.status_code == 200
    assert b"of 397" in r.data


def test_open_redirect_is_closed(client):
    r = client.post("/message/msg-0001/toggle-star", data={"next": "https://evil.example/"})
    assert r.status_code == 302
    assert "evil.example" not in r.headers["Location"]


# -- standards guards -------------------------------------------------------


def test_cache_busting_and_theme_assets(client):
    html = client.get("/inbox").get_data(as_text=True)
    assert f"style.css?v={__version__}" in html
    assert f"theme.js?v={__version__}" in html
    assert f"favicon.svg?v={__version__}" in html
    assert 'id="themeBtn"' in html
    for mode in ("light", "dark", "auto"):
        assert f'data-mode="{mode}"' in html
    js = (STATIC / "theme.js").read_text(encoding="utf-8")
    assert "gmail-mock-theme-mode" in js
    assert "prefers-color-scheme" in js


def test_no_inline_styles_csp(client):
    # CSP style-src 'self' blocks style= attributes; keep them out.
    for template in TEMPLATES.glob("*.html"):
        assert 'style="' not in template.read_text(encoding="utf-8"), template.name


def test_scrollbars_focus_and_landmarks(client):
    css = (STATIC / "style.css").read_text(encoding="utf-8")
    assert "scrollbar-gutter:stable" in css
    assert "::-webkit-scrollbar-thumb" in css
    assert ":focus-visible" in css
    html = client.get("/inbox").get_data(as_text=True)
    assert '<nav aria-label="Primary">' in html
    assert 'aria-current="page"' in html
    assert '<th class="subj" scope="col">' in html


def test_external_links_open_in_new_tab():
    for template in TEMPLATES.glob("*.html"):
        text = template.read_text(encoding="utf-8")
        for tag in re.findall(r"<a\b[^>]*>", text):
            if re.search(r'href="https?://', tag):
                assert 'target="_blank"' in tag, (template.name, tag)
                assert 'rel="noopener noreferrer"' in tag, (template.name, tag)


def _luminance(hex_color: str) -> float:
    rgb = [int(hex_color[i : i + 2], 16) / 255 for i in (1, 3, 5)]
    rgb = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in rgb]
    return 0.2126 * rgb[0] + 0.7152 * rgb[1] + 0.0722 * rgb[2]


def _contrast(a: str, b: str) -> float:
    lo, hi = sorted((_luminance(a), _luminance(b)))
    return (hi + 0.05) / (lo + 0.05)


def test_palette_contrast_aa():
    css = (STATIC / "style.css").read_text(encoding="utf-8")
    variables = {}
    for name, light, dark in re.findall(
        r"--([\w-]+):light-dark\((#[0-9a-fA-F]{6}),(#[0-9a-fA-F]{6})\)", css
    ):
        variables[name] = (light, dark)
    pairs = [
        ("ink", "bg"),
        ("ink", "surface"),
        ("muted", "bg"),
        ("muted", "surface"),
        ("blue", "surface"),
        ("red", "red-soft"),
        ("green", "green-soft"),
        ("yellow", "yellow-soft"),
    ]
    for theme in (0, 1):
        for fg, bg in pairs:
            ratio = _contrast(variables[fg][theme], variables[bg][theme])
            assert ratio >= 4.5, (fg, bg, theme, ratio)
        # White text on the primary button in both themes.
        assert _contrast("#ffffff", variables["primary-bg"][theme]) >= 4.5


def test_screenshot_manifest_matches_files():
    manifest = json.loads((ROOT / "screenshots" / "manifest.json").read_text())
    assert manifest["screenshots"]
    for shot in manifest["screenshots"]:
        path = ROOT / "screenshots" / shot["file"]
        assert path.exists() and path.stat().st_size > 10_000
        assert shot["device"] and shot["viewport"] and "emulation" in shot


# -- UI / demo fidelity -------------------------------------------------------


def test_opening_message_marks_read(client, store):
    msg = store.get("msg-0001")
    msg["read"] = False
    assert client.get("/message/msg-0001").status_code == 200
    assert store.get("msg-0001")["read"] is True


def test_filters_page_plain_language(client):
    html = client.get("/filters").get_data(as_text=True)
    assert "shouldArchive" not in html
    assert "Skip Inbox" in html
    assert "larger than 5 MB" in html
    assert 'href="#flt-13"' in html


def test_labels_page_counts_and_collapsed_exact(client):
    html = client.get("/labels").get_data(as_text=True)
    assert "Normalised-only groups — 5" in html
    assert "exact / singleton labels" in html
    assert '<th scope="col">Messages</th>' in html


def test_human_date_and_size():
    assert human_size(28_000_000).endswith("MB")
    assert human_size(180_000).endswith("KB")
    assert human_size(500) == "500 B"
    assert human_date("2026-11-15T09:00:00Z")  # never raises


def test_security_headers(client):
    r = client.get("/inbox")
    assert "default-src 'self'" in r.headers["Content-Security-Policy"]
    assert r.headers["X-Content-Type-Options"] == "nosniff"


# -- product expansion ---------------------------------------------------------


def test_bulk_actions_and_label_apply(client, store):
    r = client.post(
        "/bulk",
        data={"ids": ["msg-0001", "msg-0003"], "action": "label", "label": "Demo"},
    )
    assert r.status_code == 302
    assert "Demo" in store.get("msg-0001")["labels"]
    assert "Demo" in store.labels
    client.post("/bulk", data={"ids": ["msg-0001"], "action": "archive"})
    assert "INBOX" not in store.get("msg-0001")["labels"]
    client.post("/message/msg-0003/label", data={"label": "Demo", "action": "remove"})
    assert "Demo" not in store.get("msg-0003")["labels"]


def test_compose_lands_in_sent(client, store):
    r = client.post(
        "/compose",
        data={"to": "friend@example.com", "subject": "Hello", "body": "Body text"},
    )
    assert r.status_code == 302
    assert store.counts()["sent"] == 1
    hits = client.get("/api/search", query_string={"q": "in:sent"}).get_json()
    assert hits["count"] == 1
    assert hits["results"][0]["subject"] == "Hello"


def test_create_filter_from_search_and_apply(client, store):
    r = client.get("/filters/new", query_string={"q": "from:amazon.example.com label:Amazon"})
    assert r.status_code == 200
    assert b"amazon.example.com" in r.data
    before = store.counts()["by_label"].get("Receipts", 0)
    r = client.post(
        "/filters/new",
        data={
            "from": "orders@amazon.example.com",
            "label": "Receipts",
            "shouldArchive": "1",
            "apply_to_matching": "1",
        },
    )
    assert r.status_code == 302
    assert len(store.filters) == 25
    assert store.counts()["by_label"].get("Receipts", 0) > before


def test_filter_edit_and_delete(client, store):
    client.post(
        "/filters/flt-03/edit",
        data={"from": "homedepot.example.com", "label": "Home Depot"},
    )
    edited = next(f for f in store.filters if f["id"] == "flt-03")
    assert edited["criteria"]["from"] == "homedepot.example.com"
    client.post("/filters/flt-03/delete")
    assert all(f["id"] != "flt-03" for f in store.filters)


IMPORT_XML = """<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="http://www.w3.org/2005/Atom" xmlns:apps="http://schemas.google.com/apps/2006">
  <title>Mail Filters</title>
  <entry><category term="filter"/><title>Mail Filter</title>
    <apps:property name="from" value="orders@amazon.example.com"/>
    <apps:property name="shouldArchive" value="true"/>
    <apps:property name="label" value="Imported Amazon"/>
  </entry>
  <entry><category term="filter"/><title>Mail Filter</title>
    <apps:property name="hasTheWord" value="unsubscribe"/>
    <apps:property name="shouldMarkAsRead" value="true"/>
    <apps:property name="label" value="Imported Newsletters"/>
  </entry>
</feed>
"""


def test_settings_import_round_trip(client, store):
    r = client.post(
        "/settings/filters/import",
        data={"file": (io.BytesIO(IMPORT_XML.encode()), "gmail-filters.xml")},
        content_type="multipart/form-data",
    )
    assert r.status_code == 200
    assert b"2 filter(s) would be created" in r.data
    assert b"Also apply filter to matching conversations" in r.data
    assert len(store.filters) == 24  # preview changes nothing
    r = client.post("/settings/filters/import/create", data={"apply_to_matching": "1"})
    assert r.status_code == 302
    assert len(store.filters) == 26
    assert store.counts()["by_label"].get("Imported Amazon", 0) > 0
    # Reset removes imported filters exactly.
    client.post("/reset")
    assert len(store.filters) == 24
    assert "Imported Amazon" not in store.labels


def test_settings_import_rejects_garbage(client):
    r = client.post("/settings/filters/import", data={"xml": "not xml at all"})
    assert r.status_code == 302
    assert "error=" in r.headers["Location"]
