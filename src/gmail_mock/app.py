"""Flask app: mock Gmail inbox (local app, read-only frozen demo).

Run:  gmail-mock serve            (or python -m gmail_mock.app)
Then:  http://127.0.0.1:5000/   (next free port if 5000 is taken)

No network, no Google account, no real mail. State is in-memory and
resets to data/seed.json with POST /reset.
"""

from __future__ import annotations

import argparse
import math
import re
import socket
from collections import Counter
from datetime import date, datetime

from flask import (
    Flask,
    Response,
    abort,
    jsonify,
    redirect,
    render_template,
    request,
    url_for,
)

from . import __version__
from .search import parse_query
from .search import search as search_messages
from .store import Store, action_chips, criteria_chips, parse_filters_xml

PAGE_SIZE = 50


def human_size(num_bytes: int | float | None) -> str:
    n = float(num_bytes or 0)
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            text = f"{n:.0f}" if n >= 100 or unit == "B" else f"{n:.1f}"
            return f"{text.removesuffix('.0')} {unit}"
        n /= 1024
    return f"{n:.1f} GB"  # pragma: no cover


def human_date(iso: str) -> str:
    try:
        when = datetime.fromisoformat(str(iso).replace("Z", "+00:00"))
    except ValueError:
        return str(iso)[:10]
    today = date.today()
    day = when.date()
    if day == today:
        return when.strftime("%I:%M %p").lstrip("0")
    if (today - day).days == 1:
        return "Yesterday"
    if day.year == today.year:
        return when.strftime("%b %-d")
    return when.strftime("%b %-d, %Y")


def _safe_next(value: str | None, fallback: str) -> str:
    """Only same-site paths may be redirect targets (no open redirect)."""
    if value and value.startswith("/") and not value.startswith("//"):
        return value
    return fallback


def _filter_from_form(form) -> dict:
    criteria: dict = {}
    for key in ("from", "to", "subject", "hasTheWord", "doesNotHaveTheWord"):
        value = form.get(key, "").strip()
        if value:
            criteria[key] = value
    if form.get("hasAttachment"):
        criteria["hasAttachment"] = True
    size = form.get("size", "").strip()
    if size:
        criteria["size"] = size
        criteria["sizeOperator"] = form.get("sizeOperator", "s_sl")
        criteria["sizeUnit"] = form.get("sizeUnit", "s_smb")
    actions: dict = {}
    for key in (
        "shouldArchive",
        "shouldMarkAsRead",
        "shouldStar",
        "shouldNeverSpam",
        "shouldTrash",
        "shouldAlwaysMarkAsImportant",
        "shouldNeverMarkAsImportant",
    ):
        if form.get(key):
            actions[key] = True
    if form.get("label", "").strip():
        actions["label"] = form["label"].strip()
    if form.get("forwardTo", "").strip():
        actions["forwardTo"] = form["forwardTo"].strip()
    return {
        "id": "",
        "name": form.get("name", "").strip(),
        "criteria": criteria,
        "actions": actions,
    }


def _criteria_from_query(q: str) -> dict:
    """Pre-fill filter criteria from a search query (create-from-search)."""
    criteria: dict = {}
    actions: dict = {}
    words: list[str] = []
    for group in parse_query(q):
        for clause in group:
            if clause.negated:
                if clause.field == "text":
                    criteria["doesNotHaveTheWord"] = clause.value
                continue
            value = clause.alts[0] if clause.alts else clause.value
            if clause.field == "from":
                criteria["from"] = " OR ".join(clause.alts) if clause.alts else value
            elif clause.field == "to":
                criteria["to"] = value
            elif clause.field == "subject":
                criteria["subject"] = value
            elif clause.field == "label":
                actions["label"] = value
            elif clause.field == "has" and clause.value == "attachment":
                criteria["hasAttachment"] = True
            elif clause.field in {"larger", "smaller"}:
                m = re.match(r"^(\d+(?:\.\d+)?)\s*([kmg]?b?)?$", clause.value, re.I)
                if m:
                    suffix = (m.group(2) or "").lower()
                    criteria["size"] = m.group(1)
                    criteria["sizeOperator"] = "s_sl" if clause.field == "larger" else "s_ss"
                    criteria["sizeUnit"] = (
                        "s_skb"
                        if suffix.startswith("k")
                        else "s_smb"
                        if suffix[:1] in {"m", "g"}
                        else "s_sb"
                    )
            elif clause.field == "text":
                words.append(value)
    if words:
        criteria["hasTheWord"] = " ".join(words)
    return {"id": "", "name": "", "criteria": criteria, "actions": actions}


def create_app(
    store: Store | None = None,
    demo_readonly: bool = False,
    demo_build_date: str = "",
) -> Flask:
    app = Flask(__name__)
    app.config["STORE"] = store or Store()
    # Read-only demo mode is what demo/freeze_demo.py renders into the
    # static GitHub Pages site: mutation controls are removed from the
    # templates, POST routes refuse, and opening a message does not
    # mark it read. Off by default, so the local app is unchanged.
    app.config["DEMO_READONLY"] = demo_readonly
    app.config["DEMO_BUILD_DATE"] = demo_build_date
    app.jinja_env.filters["human_size"] = human_size
    app.jinja_env.filters["human_date"] = human_date

    @app.after_request
    def _headers(response: Response) -> Response:
        response.headers.setdefault(
            "Content-Security-Policy",
            "default-src 'self'; img-src 'self' data:; style-src 'self'; "
            "script-src 'self'; base-uri 'none'; form-action 'self'; "
            "frame-ancestors 'none'",
        )
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        return response

    @app.before_request
    def _demo_readonly_guard():
        if not app.config["DEMO_READONLY"]:
            return None
        if request.method == "POST":
            abort(405)
        if request.endpoint in {"compose", "filter_new", "filter_edit"}:
            abort(404)
        return None

    @app.context_processor
    def _context():
        store = app.config["STORE"]
        return {
            "demo_readonly": app.config["DEMO_READONLY"],
            "demo_build_date": app.config["DEMO_BUILD_DATE"],
            "counts": store.counts(),
            "labels": store.sidebar_labels(),
            "version": __version__,
            "asset_url": lambda name: url_for("static", filename=name) + f"?v={__version__}",
        }

    @app.errorhandler(404)
    def _not_found(_err):
        return render_template(
            "error.html", code=404, message="That page or message isn't in the mock."
        ), 404

    def store() -> Store:
        return app.config["STORE"]

    @app.route("/")
    def index():
        return redirect(url_for("inbox"))

    @app.route("/inbox")
    def inbox():
        q = request.args.get("q", "").strip()
        label = request.args.get("label", "").strip()
        try:
            page = max(1, int(request.args.get("page", 1) or 1))
        except (TypeError, ValueError):
            page = 1
        msgs = store().messages
        if label:
            msgs = [m for m in msgs if label in m.get("labels", [])]
        elif not q:
            msgs = [m for m in msgs if "INBOX" in m.get("labels", [])]
        if q:
            msgs = search_messages(msgs, q)
        else:
            msgs = sorted(msgs, key=lambda m: m.get("date", ""), reverse=True)
        total = len(msgs)
        pages = max(1, math.ceil(total / PAGE_SIZE))
        page = min(page, pages)
        start = (page - 1) * PAGE_SIZE
        thread_counts = Counter(m["thread_id"] for m in store().messages)
        return render_template(
            "inbox.html",
            messages=msgs[start : start + PAGE_SIZE],
            q=q,
            label=label,
            page=page,
            pages=pages,
            total=total,
            page_size=PAGE_SIZE,
            range_start=start + 1 if total else 0,
            range_end=min(start + PAGE_SIZE, total),
            thread_counts=thread_counts,
            reset_done=request.args.get("reset") == "1",
        )

    @app.route("/message/<msg_id>")
    def message(msg_id: str):
        msg = store().get(msg_id)
        if msg is None:
            abort(404)
        if not app.config["DEMO_READONLY"]:
            msg["read"] = True  # opening marks read, like Gmail
        thread = [m for m in store().messages if m["thread_id"] == msg["thread_id"]]
        thread.sort(key=lambda m: m.get("date", ""))
        return render_template("message.html", msg=msg, thread=thread)

    @app.route("/message/<msg_id>/toggle-star", methods=["POST"])
    def toggle_star(msg_id: str):
        msg = store().get(msg_id)
        if msg is None:
            abort(404)
        msg["starred"] = not msg.get("starred")
        return redirect(_safe_next(request.form.get("next"), url_for("inbox")))

    @app.route("/message/<msg_id>/toggle-read", methods=["POST"])
    def toggle_read(msg_id: str):
        msg = store().get(msg_id)
        if msg is None:
            abort(404)
        msg["read"] = not msg.get("read")
        return redirect(_safe_next(request.form.get("next"), url_for("inbox")))

    @app.route("/message/<msg_id>/archive", methods=["POST"])
    def archive(msg_id: str):
        msg = store().get(msg_id)
        if msg is None:
            abort(404)
        store().remove_label(msg, "INBOX")
        return redirect(url_for("inbox"))

    @app.route("/message/<msg_id>/delete", methods=["POST"])
    def delete(msg_id: str):
        msg = store().get(msg_id)
        if msg is None:
            abort(404)
        msg["labels"] = ["TRASH"]
        return redirect(url_for("inbox"))

    @app.route("/message/<msg_id>/label", methods=["POST"])
    def message_label(msg_id: str):
        msg = store().get(msg_id)
        if msg is None:
            abort(404)
        label = request.form.get("label", "").strip() or request.form.get("new_label", "").strip()
        if request.form.get("action") == "remove":
            store().remove_label(msg, label)
        elif label:
            store().apply_label(msg, label)
        return redirect(url_for("message", msg_id=msg_id))

    @app.route("/bulk", methods=["POST"])
    def bulk():
        ids = request.form.getlist("ids")
        store().bulk(ids, request.form.get("action", ""), request.form.get("label", ""))
        return redirect(_safe_next(request.form.get("next"), url_for("inbox")))

    @app.route("/compose", methods=["GET", "POST"])
    def compose():
        if request.method == "POST":
            msg = store().compose(
                request.form.get("to", "").strip(),
                request.form.get("subject", "").strip(),
                request.form.get("body", ""),
            )
            return redirect(url_for("message", msg_id=msg["id"]))
        return render_template(
            "compose.html",
            to=request.args.get("to", ""),
            subject=request.args.get("subject", ""),
        )

    @app.route("/labels")
    def labels():
        return render_template(
            "labels.html", verify=store().label_verify(), plan=store().rename_plan()
        )

    @app.route("/labels/apply-rename", methods=["POST"])
    def apply_rename():
        edits = store().apply_rename()
        return render_template(
            "labels.html",
            verify=store().label_verify(),
            plan=store().rename_plan(),
            applied=edits,
        )

    def _filters_view(template: str, **extra):
        rows = [
            {
                "filter": f,
                "criteria": criteria_chips(f.get("criteria", {})),
                "actions": action_chips(f.get("actions", {})),
            }
            for f in store().filters
        ]
        return render_template(
            template,
            rows=rows,
            filters=store().filters,
            security=store().filter_security(),
            duplicates=store().duplicate_filters(),
            **extra,
        )

    @app.route("/filters")
    def filters():
        return _filters_view("filters.html")

    @app.route("/filters/export")
    def filters_export():
        return Response(
            store().filters_xml(),
            mimetype="application/xml",
            headers={"Content-Disposition": "attachment; filename=mailFilters.xml"},
        )

    @app.route("/filters/new", methods=["GET", "POST"])
    def filter_new():
        if request.method == "POST":
            filt = _filter_from_form(request.form)
            created = store().add_filter(filt)
            touched = (
                store().apply_filter_to_matching(created)
                if request.form.get("apply_to_matching")
                else 0
            )
            return redirect(url_for("filters", created=created["id"], touched=touched))
        q = request.args.get("q", "").strip()
        filt = _criteria_from_query(q) if q else {"criteria": {}, "actions": {}}
        return render_template(
            "filter_form.html",
            filt=filt,
            q=q,
            editing=None,
            criteria=criteria_chips(filt["criteria"]),
        )

    @app.route("/filters/<filter_id>/edit", methods=["GET", "POST"])
    def filter_edit(filter_id: str):
        existing = next((f for f in store().filters if f["id"] == filter_id), None)
        if existing is None:
            abort(404)
        if request.method == "POST":
            store().update_filter(filter_id, _filter_from_form(request.form))
            return redirect(url_for("filters"))
        return render_template(
            "filter_form.html",
            filt=existing,
            q="",
            editing=filter_id,
            criteria=criteria_chips(existing.get("criteria", {})),
        )

    @app.route("/filters/<filter_id>/delete", methods=["POST"])
    def filter_delete(filter_id: str):
        store().delete_filter(filter_id)
        return redirect(_safe_next(request.form.get("next"), url_for("filters")))

    @app.route("/settings/filters")
    def settings_filters():
        return _filters_view(
            "settings.html",
            imported=request.args.get("imported"),
            touched=request.args.get("touched"),
            error=request.args.get("error", ""),
        )

    @app.route("/settings/filters/import", methods=["POST"])
    def settings_import_preview():
        upload = request.files.get("file")
        if upload and upload.filename:
            text = upload.read().decode("utf-8", errors="replace")
        else:
            text = request.form.get("xml", "")
        try:
            parsed = parse_filters_xml(text)
        except ValueError as exc:
            return redirect(url_for("settings_filters", error=str(exc)))
        store().pending_import = parsed
        rows = [
            {
                "filter": f,
                "criteria": criteria_chips(f.get("criteria", {})),
                "actions": action_chips(f.get("actions", {})),
            }
            for f in parsed
        ]
        return render_template("import_preview.html", rows=rows)

    @app.route("/settings/filters/import/create", methods=["POST"])
    def settings_import_create():
        parsed = store().pending_import
        if not parsed:
            return redirect(
                url_for("settings_filters", error="Nothing to import — choose a file first.")
            )
        created, touched = store().import_filters(
            parsed, bool(request.form.get("apply_to_matching"))
        )
        store().pending_import = []
        return redirect(url_for("settings_filters", imported=created, touched=touched))

    @app.route("/search")
    def demo_search():
        """Client-side search page for the frozen demo (demo mode only)."""
        if not app.config["DEMO_READONLY"]:
            abort(404)
        return render_template("search.html", q=request.args.get("q", "").strip())

    @app.route("/search-index.json")
    def demo_search_index():
        """Seed index the frozen demo search runs over (demo mode only)."""
        if not app.config["DEMO_READONLY"]:
            abort(404)
        fields = (
            "id",
            "from_name",
            "from_email",
            "to",
            "subject",
            "snippet",
            "body",
            "labels",
            "read",
            "starred",
            "important",
            "has_attachment",
            "size_bytes",
            "date",
        )
        return jsonify([{key: msg.get(key) for key in fields} for msg in store().messages])

    @app.route("/api/search")
    def api_search():
        q = request.args.get("q", "")
        msgs = search_messages(store().messages, q)
        return jsonify(
            {
                "query": q,
                "count": len(msgs),
                "results": [
                    {
                        "id": m["id"],
                        "from": m["from_name"],
                        "subject": m["subject"],
                        "date": m["date"],
                        "labels": m["labels"],
                    }
                    for m in msgs[:50]
                ],
            }
        )

    @app.route("/reset", methods=["POST"])
    def reset():
        store().reset()
        return redirect(url_for("inbox", reset=1))

    return app


def _free_port(host: str, start: int, attempts: int = 10) -> int:
    for port in range(start, start + attempts):
        with socket.socket() as sock:
            try:
                sock.bind((host, port))
            except OSError:
                continue
            return port
    return start


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="gmail-mock")
    sub = parser.add_subparsers(dest="cmd", required=True)
    serve = sub.add_parser("serve", help="serve the mock inbox on localhost")
    serve.add_argument("--port", type=int, default=5000)
    serve.add_argument("--host", default="127.0.0.1")
    sub.add_parser("seed", help="regenerate data/seed.json from seed 42")
    args = parser.parse_args(argv)
    if args.cmd == "seed":
        from .seed import main as seed_main

        seed_main()
        return
    port = _free_port(args.host, args.port)
    if port != args.port:
        print(f"Port {args.port} is taken; serving on http://{args.host}:{port}/")
    else:
        print(f"Serving on http://{args.host}:{port}/")
    create_app().run(host=args.host, port=port, debug=False)


if __name__ == "__main__":
    main()
