"""Flask app: local-only mock Gmail inbox.

Run:  gmail-mock serve            (or python -m gmail_mock.app)
Then:  http://127.0.0.1:5000/

No network, no Google account, no real mail. State is in-memory and
resets to data/seed.json with POST /reset.
"""
from __future__ import annotations

import argparse

from flask import Flask, abort, jsonify, redirect, render_template, request, Response, url_for

from .search import search as search_messages
from .store import Store

PAGE_SIZE = 50


def create_app(store: Store | None = None) -> Flask:
    app = Flask(__name__)
    app.config["STORE"] = store or Store()

    @app.context_processor
    def _counts():
        store = app.config["STORE"]
        return {"counts": store.counts(),
                "labels": sorted(set(store.labels))}

    @app.route("/")
    def index():
        return redirect(url_for("inbox"))

    @app.route("/inbox")
    def inbox():
        store = app.config["STORE"]
        q = request.args.get("q", "").strip()
        label = request.args.get("label", "").strip()
        page = max(1, int(request.args.get("page", 1) or 1))
        msgs = store.messages
        if label:
            msgs = [m for m in msgs if label in m.get("labels", [])]
        elif not q:
            msgs = [m for m in msgs if "INBOX" in m.get("labels", [])]
        if q:
            msgs = search_messages(msgs, q)
        else:
            msgs = sorted(msgs, key=lambda m: m.get("date", ""), reverse=True)
        total = len(msgs)
        start = (page - 1) * PAGE_SIZE
        return render_template("inbox.html", messages=msgs[start:start + PAGE_SIZE],
                               q=q, label=label, page=page, total=total,
                               page_size=PAGE_SIZE,
                               labels=sorted(set(store.labels)))

    @app.route("/message/<msg_id>")
    def message(msg_id: str):
        store = app.config["STORE"]
        msg = store.get(msg_id)
        if msg is None:
            abort(404)
        thread = [m for m in store.messages if m["thread_id"] == msg["thread_id"]]
        thread.sort(key=lambda m: m.get("date", ""))
        return render_template("message.html", msg=msg, thread=thread)

    @app.route("/message/<msg_id>/toggle-star", methods=["POST"])
    def toggle_star(msg_id: str):
        msg = app.config["STORE"].get(msg_id)
        if msg is None:
            abort(404)
        msg["starred"] = not msg.get("starred")
        return redirect(request.form.get("next") or url_for("inbox"))

    @app.route("/message/<msg_id>/toggle-read", methods=["POST"])
    def toggle_read(msg_id: str):
        msg = app.config["STORE"].get(msg_id)
        if msg is None:
            abort(404)
        msg["read"] = not msg.get("read")
        return redirect(request.form.get("next") or url_for("inbox"))

    @app.route("/message/<msg_id>/archive", methods=["POST"])
    def archive(msg_id: str):
        msg = app.config["STORE"].get(msg_id)
        if msg is None:
            abort(404)
        msg["labels"] = [lab for lab in msg.get("labels", []) if lab != "INBOX"]
        return redirect(url_for("inbox"))

    @app.route("/message/<msg_id>/delete", methods=["POST"])
    def delete(msg_id: str):
        msg = app.config["STORE"].get(msg_id)
        if msg is None:
            abort(404)
        msg["labels"] = ["TRASH"]
        return redirect(url_for("inbox"))

    @app.route("/labels")
    def labels():
        store = app.config["STORE"]
        return render_template("labels.html", verify=store.label_verify(),
                               plan=store.rename_plan())

    @app.route("/labels/apply-rename", methods=["POST"])
    def apply_rename():
        edits = app.config["STORE"].apply_rename()
        return render_template("labels.html",
                               verify=app.config["STORE"].label_verify(),
                               plan=[], applied=edits)

    @app.route("/filters")
    def filters():
        store = app.config["STORE"]
        return render_template("filters.html", filters=store.filters,
                               security=store.filter_security(),
                               duplicates=store.duplicate_filters())

    @app.route("/filters/export")
    def filters_export():
        xml = app.config["STORE"].filters_xml()
        return Response(xml, mimetype="application/xml",
                        headers={"Content-Disposition":
                                 "attachment; filename=mailFilters.xml"})

    @app.route("/api/search")
    def api_search():
        q = request.args.get("q", "")
        msgs = search_messages(app.config["STORE"].messages, q)
        return jsonify({"query": q, "count": len(msgs),
                        "results": [{"id": m["id"], "from": m["from_name"],
                                     "subject": m["subject"], "date": m["date"],
                                     "labels": m["labels"]} for m in msgs[:50]]})

    @app.route("/reset", methods=["POST"])
    def reset():
        app.config["STORE"].reset()
        return redirect(url_for("inbox"))

    return app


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
    create_app().run(host=args.host, port=args.port, debug=False)


if __name__ == "__main__":
    main()
