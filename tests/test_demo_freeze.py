"""Guard tests for the read-only frozen Pages demo (v0.4.0).

The freeze is the contract: no POST forms, no mutation endpoints, the
read-only banner on every page, every internal link resolves to a
frozen file, and demo mode stays off by default so the local app keeps
mutating exactly as before.
"""

import importlib.util
import json
import os
import re
from pathlib import Path
from urllib.parse import unquote, urlsplit

import pytest

from gmail_mock.app import create_app
from gmail_mock.store import Store

ROOT = Path(__file__).resolve().parents[1]

_spec = importlib.util.spec_from_file_location("freeze_demo", ROOT / "demo" / "freeze_demo.py")
freeze_demo = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(freeze_demo)


@pytest.fixture(scope="module")
def frozen(tmp_path_factory):
    out = tmp_path_factory.mktemp("site")
    stats = freeze_demo.freeze(out, build_date="2026-12-30")
    return out, stats


def _pages(out: Path) -> list[Path]:
    return sorted(out.rglob("*.html"))


def test_freeze_counts(frozen):
    out, stats = frozen
    assert stats["messages"] == 400
    assert stats["labels"] == 42
    assert len(list((out / "message").glob("*.html"))) == 400
    # 42 sidebar labels plus SPAM/TRASH chip views, some paginated.
    assert len(list((out / "label").glob("*.html"))) >= 44
    assert (out / "index.html").is_file()
    assert (out / "404.html").is_file()
    assert (out / "mailFilters.xml").is_file()
    assert (out / "search.html").is_file()


def test_every_frozen_page_has_banner_and_no_mutation_controls(frozen):
    out, _stats = frozen
    for page in _pages(out):
        text = page.read_text(encoding="utf-8")
        assert "Read-only demo." in text, page
        assert "2026-12-30" in text, page
        assert 'method="post"' not in text, page
        for endpoint in (
            "toggle-star",
            "toggle-read",
            "/archive",
            "/bulk",
            "/compose",
            "/reset",
            "apply-rename",
            "filters/new",
            "filters/import",
            "message_label",
        ):
            assert endpoint not in text, (page, endpoint)
        assert ">Compose<" not in text, page
        assert "Reset demo" not in text, page


def test_every_internal_link_resolves(frozen):
    out, _stats = frozen
    for page in _pages(out):
        text = page.read_text(encoding="utf-8")
        for _attr, url in re.findall(r'\b(href|src|action)="([^"]*)"', text):
            if url.startswith(("http://", "https://", "#", "mailto:", "data:")):
                continue
            path = unquote(urlsplit(url).path)
            if not path:
                continue
            target = Path(os.path.normpath(page.parent / path))
            assert target.is_file(), (page, url)


def test_search_index_covers_all_messages(frozen):
    out, _stats = frozen
    index = json.loads((out / "search-index.json").read_text(encoding="utf-8"))
    assert len(index) == 400
    assert {row["id"] for row in index} == {f"msg-{n:04d}" for n in range(1, 401)}
    for row in index:
        for key in ("from_email", "subject", "body", "labels", "date"):
            assert key in row


def test_demo_mode_off_by_default_local_app_still_mutates():
    store = Store()
    app = create_app(store)
    assert app.config["DEMO_READONLY"] is False
    client = app.test_client()
    msg = store.messages[0]
    was_starred = bool(msg.get("starred"))
    response = client.post(f"/message/{msg['id']}/toggle-star")
    assert response.status_code == 302
    assert bool(msg.get("starred")) is not was_starred
    assert client.get("/search").status_code == 404
    assert "Read-only demo." not in client.get("/inbox").get_data(as_text=True)


def test_demo_mode_refuses_mutations_and_preserves_read_state():
    store = Store()
    app = create_app(store, demo_readonly=True, demo_build_date="2026-12-30")
    client = app.test_client()
    unread = next(m for m in store.messages if not m.get("read"))
    assert client.get(f"/message/{unread['id']}").status_code == 200
    assert not unread.get("read"), "demo message view must not mark read"
    assert client.post("/reset").status_code == 405
    assert client.post(f"/message/{unread['id']}/toggle-star").status_code == 405
    assert client.get("/compose").status_code == 404
    assert client.get("/filters/new").status_code == 404
    html = client.get("/inbox").get_data(as_text=True)
    assert "Read-only demo." in html
    assert 'method="post"' not in html
