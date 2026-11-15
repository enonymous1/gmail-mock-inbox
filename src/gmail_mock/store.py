"""In-memory store over data/seed.json.

Loads the seed once, serves a working copy for the demo session, and
can reset back to the seed. Actions (archive/star/read/label/delete)
mutate the working copy only — the seed file on disk is never written
by the web app, so Reset always restores the exact demo state.
"""
from __future__ import annotations

import copy
import json
from pathlib import Path

from . import labels as label_mod


def seed_path() -> Path:
    return Path(__file__).resolve().parents[2] / "data" / "seed.json"


class Store:
    def __init__(self, path: Path | None = None):
        self.path = path or seed_path()
        doc = json.loads(self.path.read_text(encoding="utf-8"))
        self.meta = doc["meta"]
        self.labels = list(doc["labels"])
        self.filters = copy.deepcopy(doc["filters"])
        self._seed_messages = copy.deepcopy(doc["messages"])
        self.messages: list[dict] = copy.deepcopy(self._seed_messages)

    def reset(self) -> None:
        self.messages = copy.deepcopy(self._seed_messages)
        self.labels = list(self.labels)  # labels list itself is seed state

    def get(self, msg_id: str) -> dict | None:
        return next((m for m in self.messages if m["id"] == msg_id), None)

    def counts(self) -> dict:
        from collections import Counter
        c: Counter[str] = Counter()
        unread: Counter[str] = Counter()
        for m in self.messages:
            for lab in m.get("labels", []):
                c[lab] += 1
                if not m.get("read"):
                    unread[lab] += 1
        return {"total": len(self.messages),
                "inbox": c.get("INBOX", 0),
                "inbox_unread": unread.get("INBOX", 0),
                "starred": sum(1 for m in self.messages if m.get("starred")),
                "spam": c.get("SPAM", 0), "trash": c.get("TRASH", 0),
                "by_label": dict(c), "unread_by_label": dict(unread)}

    def label_verify(self) -> dict:
        used = sorted({lab for m in self.messages for lab in m["labels"]
                       if lab not in {"INBOX", "SENT", "SPAM", "TRASH"}})
        # Include declared labels with zero messages as singletons too.
        all_labels = sorted(set(self.labels) | set(used))
        return label_mod.verify(all_labels)

    def rename_plan(self) -> list[dict]:
        all_labels = sorted(set(self.labels) |
                            {lab for m in self.messages for lab in m["labels"]})
        return label_mod.rename_plan(all_labels)

    def apply_rename(self) -> int:
        plan = self.rename_plan()
        edits = label_mod.apply_rename(self.messages, plan)
        # Fold the declared label list the same way.
        mapping = {p["from"]: p["to"] for p in plan}
        self.labels = sorted({mapping.get(l, l) for l in self.labels})
        return edits

    # -- filter security check (same heuristics as gmail-filter-builder) --
    def filter_security(self) -> dict:
        high, medium = [], []
        sensitive = ("bank", "password", "security", "verify", "payment",
                     "invoice", "billing", "credit", "login", "reset",
                     "tax", "irs")
        for f in self.filters:
            crit = f.get("criteria", {})
            act = f.get("actions", {})
            text = " ".join(str(v) for v in crit.values()).lower()
            if act.get("forwardTo"):
                high.append({"id": f["id"], "name": f["name"],
                             "why": "Forwards mail to another address"})
            elif not crit and act.get("shouldTrash"):
                high.append({"id": f["id"], "name": f["name"],
                             "why": "Matches all mail, then deletes it"})
            elif act.get("shouldTrash") and any(s in text for s in sensitive):
                medium.append({"id": f["id"], "name": f["name"],
                              "why": "Deletes mail from a sensitive sender"})
            elif act.get("shouldNeverSpam") and act.get("shouldArchive"):
                medium.append({"id": f["id"], "name": f["name"],
                              "why": "Never Spam + Skip Inbox together"})
        # Dedupe by filter id, preserving order.
        def dedupe(rows):
            seen, out = set(), []
            for r in rows:
                if r["id"] not in seen:
                    seen.add(r["id"])
                    out.append(r)
            return out
        return {"high": dedupe(high), "medium": dedupe(medium)}

    def duplicate_filters(self) -> list[list[dict]]:
        from collections import defaultdict
        groups: dict[str, list[dict]] = defaultdict(list)
        for f in self.filters:
            key = json.dumps({"c": f.get("criteria", {}),
                              "a": f.get("actions", {})}, sort_keys=True)
            groups[key].append(f)
        return [g for g in groups.values() if len(g) > 1]

    def filters_xml(self) -> str:
        """Render filters as Gmail's own mailFilters.xml (Atom feed)."""
        def esc(s: str) -> str:
            return (s.replace("&", "&amp;").replace("<", "&lt;")
                     .replace(">", "&gt;").replace('"', "&quot;"))
        entries = []
        for f in self.filters:
            crit, act = f.get("criteria", {}), f.get("actions", {})
            props = []
            if crit.get("from"):
                props.append(f'<apps:property name="from" value="{esc(crit["from"])}"/>')
            if crit.get("subject"):
                props.append(f'<apps:property name="subject" value="{esc(crit["subject"])}"/>')
            if crit.get("hasAttachment"):
                props.append('<apps:property name="hasAttachment" value="true"/>')
            if crit.get("size"):
                props.append(f'<apps:property name="size" value="{esc(crit["size"])}"/>')
                props.append(f'<apps:property name="sizeOperator" value="{esc(crit.get("sizeOperator", "larger"))}"/>')
            if act.get("label"):
                props.append(f'<apps:property name="label" value="{esc(act["label"])}"/>')
            if act.get("shouldArchive"):
                props.append('<apps:property name="shouldArchive" value="true"/>')
            if act.get("shouldStar"):
                props.append('<apps:property name="shouldStar" value="true"/>')
            if act.get("shouldNeverSpam"):
                props.append('<apps:property name="shouldNeverSpam" value="true"/>')
            if act.get("shouldTrash"):
                props.append('<apps:property name="shouldTrash" value="true"/>')
            if act.get("forwardTo"):
                props.append(f'<apps:property name="forwardTo" value="{esc(act["forwardTo"])}"/>')
            entries.append(
                f'  <entry>\n    <category term="filter"/>\n    <title>{esc(f["name"])}</title>\n'
                + "\n".join(f"    {p}" for p in props) + "\n  </entry>")
        return ('<?xml version="1.0" encoding="UTF-8"?>\n'
                '<feed xmlns="http://www.w3.org/2005/Atom" '
                'xmlns:apps="http://schemas.google.com/apps/2006">\n'
                + "\n".join(entries) + "\n</feed>\n")
