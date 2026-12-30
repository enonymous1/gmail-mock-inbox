"""Freeze the read-only demo into static HTML for GitHub Pages.

Seeds a fresh in-memory Store, renders every read-only route through
the Flask test client in DEMO_READONLY mode (mutation controls removed
by the templates, POST routes refused), and rewrites internal links to
relative paths so the output works under the /gmail-mock-inbox/
subpath, any other subpath, and plain local serving alike. An internal
link with no frozen target fails the freeze loudly instead of shipping
a dead link.

Usage: python demo/freeze_demo.py --out _site
The local app is untouched; demo behaviour is the DEMO_READONLY flag.
"""

from __future__ import annotations

import argparse
import hashlib
import html
import math
import posixpath
import re
import shutil
from datetime import date
from pathlib import Path
from urllib.parse import parse_qsl, quote, unquote, urlencode, urlsplit

from gmail_mock.app import PAGE_SIZE, create_app
from gmail_mock.search import search as search_messages
from gmail_mock.store import Store

ROOT = Path(__file__).resolve().parent.parent
STATIC = ROOT / "src" / "gmail_mock" / "static"
ASSETS = ("style.css", "theme.js", "search.js", "favicon.svg")
PRESET_VIEWS = {
    "is:starred": "starred",
    "in:sent": "sent",
    "in:spam": "spam",
    "in:trash": "trash",
    "in:all": "all-mail",
}
_ATTR_RE = re.compile(r'\b(href|src|action|data-message-url)="([^"]*)"')


def slug(text: str) -> str:
    """Filesystem-safe label slug, hash-suffixed so spellings never collide."""
    base = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:48].strip("-")
    digest = hashlib.sha1(text.encode("utf-8")).hexdigest()[:6]
    return f"{base}-{digest}" if base else digest


def _pages(total: int) -> int:
    return max(1, math.ceil(total / PAGE_SIZE))


def frozen_urls(store: Store) -> dict[tuple[str, tuple[tuple[str, str], ...]], str]:
    """Map (path, sorted query) to the output file, site-relative."""
    urls: dict[tuple[str, tuple[tuple[str, str], ...]], str] = {}

    def add(path: str, query: dict[str, str], out: str) -> None:
        urls[(path, tuple(sorted(query.items())))] = out

    counts = store.counts()
    add("/", {}, "index.html")
    add("/inbox", {}, "index.html")
    for page in range(2, _pages(counts["inbox"]) + 1):
        add("/inbox", {"page": str(page)}, f"inbox/page-{page}.html")
    # Sidebar labels plus system labels that message chips link to
    # (SPAM, TRASH), so every chip has a frozen target.
    chip_labels = {lab for msg in store.messages for lab in msg.get("labels", [])}
    extra_labels = sorted(chip_labels - set(store.sidebar_labels()) - {"INBOX", "SENT"})
    for label in store.sidebar_labels() + extra_labels:
        total = counts["by_label"].get(label, 0)
        add("/inbox", {"label": label}, f"label/{slug(label)}.html")
        for page in range(2, _pages(total) + 1):
            add(
                "/inbox",
                {"label": label, "page": str(page)},
                f"label/{slug(label)}-page-{page}.html",
            )
    for query, name in PRESET_VIEWS.items():
        total = len(search_messages(store.messages, query))
        add("/inbox", {"q": query}, f"views/{name}.html")
        for page in range(2, _pages(total) + 1):
            add("/inbox", {"q": query, "page": str(page)}, f"views/{name}-page-{page}.html")
    for msg in store.messages:
        add(f"/message/{msg['id']}", {}, f"message/{msg['id']}.html")
    add("/labels", {}, "labels.html")
    add("/filters", {}, "filters.html")
    add("/settings/filters", {}, "settings.html")
    add("/filters/export", {}, "mailFilters.xml")
    add("/search", {}, "search.html")
    add("/search-index.json", {}, "search-index.json")
    for asset in ASSETS:
        add(f"/static/{asset}", {}, f"static/{asset}")
    return urls


def _normalize(params: dict[str, str]) -> dict[str, str]:
    """Drop empty values and defaults so template links match keys."""
    params = {key: value for key, value in params.items() if value}
    if params.get("page") == "1":
        params.pop("page")
    params.pop("reset", None)
    return params


def _relative(from_out: str, target: str) -> str:
    start = posixpath.dirname(from_out) or "."
    rel = posixpath.relpath(target, start)
    return "/".join(quote(part) for part in rel.split("/"))


class Rewriter:
    """Rewrite internal links in one frozen page to relative paths."""

    def __init__(
        self,
        urls: dict[tuple[str, tuple[tuple[str, str], ...]], str],
        from_out: str,
    ) -> None:
        self.urls = urls
        self.from_out = from_out

    def _map(self, url: str) -> str:
        split = urlsplit(html.unescape(url))
        path = unquote(split.path)
        params = _normalize(dict(parse_qsl(split.query)))
        if path == "/search":
            # Client-side search keeps its query for search.js to read.
            target = _relative(self.from_out, "search.html")
            return target + ("?" + urlencode(params) if params else "")
        if path.startswith("/static/"):
            hit = self.urls.get((path, ()))
            if hit:
                query = split.query
                return _relative(self.from_out, hit) + (f"?{query}" if query else "")
        hit = self.urls.get((path, tuple(sorted(params.items()))))
        if hit is None:
            raise RuntimeError(f"internal link {url!r} in {self.from_out} has no frozen target")
        target = _relative(self.from_out, hit)
        if split.fragment:
            target += f"#{split.fragment}"
        return target

    def __call__(self, text: str) -> str:
        def replace(match: re.Match[str]) -> str:
            attr, url = match.group(1), match.group(2)
            if url == "/message/__ID__":
                # search.js substitutes the id; frozen pages are files.
                return f'{attr}="{_relative(self.from_out, "message/__ID__.html")}"'
            if not url.startswith("/") or url.startswith("//"):
                return match.group(0)
            return f'{attr}="{self._map(url)}"'

        return _ATTR_RE.sub(replace, text)


def freeze(out: Path, build_date: str | None = None) -> dict[str, int]:
    """Render the demo into *out*; return page/file/byte counts."""
    store = Store()
    urls = frozen_urls(store)
    app = create_app(
        store,
        demo_readonly=True,
        demo_build_date=build_date or date.today().isoformat(),
    )
    client = app.test_client()
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)

    # One render per output file; several request URLs can share a file
    # ("/" and "/inbox" both land on index.html).
    renders: dict[str, str] = {}
    for (path, query), out_rel in sorted(urls.items()):
        request_url = path + ("?" + urlencode(query) if query else "")
        if out_rel not in renders or path == "/inbox":
            renders[out_rel] = request_url
    print(f"freezing {len(renders)} files into {out}")
    total_bytes = 0
    for index, (out_rel, request_url) in enumerate(sorted(renders.items()), 1):
        if out_rel.startswith("static/"):
            body = (STATIC / Path(out_rel).name).read_bytes()
        else:
            response = client.get(request_url)
            if response.status_code != 200:
                raise RuntimeError(f"GET {request_url} returned {response.status_code}")
            if out_rel.endswith(".html"):
                text = Rewriter(urls, out_rel)(response.get_data(as_text=True))
                body = text.encode("utf-8")
            else:
                body = response.get_data()
        target = out / out_rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(body)
        total_bytes += len(body)
        if index % 100 == 0:
            print(f"  {index}/{len(renders)} files")

    # The 404 page GitHub Pages serves for unknown paths. Its links are
    # rewritten relative to the site root, which is where Pages serves
    # it from for this project site.
    response = client.get("/no-such-page-in-the-mock")
    if response.status_code != 404:
        raise RuntimeError(f"404 probe returned {response.status_code}")
    text = Rewriter(urls, "404.html")(response.get_data(as_text=True))
    (out / "404.html").write_text(text, encoding="utf-8")
    total_bytes += len(text.encode("utf-8"))

    stats = {
        "files": len(renders) + 1,
        "pages": sum(1 for name in renders if name.endswith(".html")) + 1,
        "messages": len(store.messages),
        "labels": len(store.sidebar_labels()),
        "bytes": total_bytes,
    }
    print(
        "froze {pages} pages ({files} files, {bytes} bytes) "
        "for {messages} messages and {labels} labels".format(**stats)
    )
    return stats


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--out",
        type=Path,
        default=Path("_site"),
        help="output directory for the frozen site",
    )
    args = parser.parse_args()
    freeze(args.out.resolve())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
