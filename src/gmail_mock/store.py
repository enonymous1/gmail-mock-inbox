"""In-memory store over data/seed.json.

Loads the seed once, serves a working copy for the demo session, and
can reset back to the seed. Actions mutate the working copy only —
the seed file on disk is never written by the web app, so Reset
always restores the exact demo state (messages, labels, and filters).

Message dates are shifted at load so the newest seeded message lands
today (local date), preserving every relative offset. The seed file
stays deterministic; the demo inbox never looks a month stale.
"""

from __future__ import annotations

import copy
import json
import re
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from . import labels as label_mod
from .search import parse_size

SYSTEM_LABELS = {"INBOX", "SENT", "SPAM", "TRASH"}
SENSITIVE_WORDS = (
    "bank",
    "password",
    "security",
    "verify",
    "payment",
    "invoice",
    "billing",
    "credit",
    "login",
    "reset",
    "tax",
    "irs",
)

_CRITERIA_PROPS = {
    "from": "from",
    "to": "to",
    "subject": "subject",
    "hasTheWord": "hasTheWord",
    "doesNotHaveTheWord": "doesNotHaveTheWord",
}
_ACTION_BOOL_PROPS = {
    "shouldArchive",
    "shouldMarkAsRead",
    "shouldStar",
    "shouldNeverSpam",
    "shouldTrash",
    "shouldAlwaysMarkAsImportant",
    "shouldNeverMarkAsImportant",
}
_SIZE_UNITS = {"s_sb": ("bytes", 1), "s_skb": ("KB", 1024), "s_smb": ("MB", 1024**2)}
_SIZE_OPERATORS = {"s_sl": "larger", "s_ss": "smaller"}


def seed_path() -> Path:
    return Path(__file__).resolve().parents[2] / "data" / "seed.json"


def _parse_iso(value: str) -> datetime | None:
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except (ValueError, AttributeError):
        return None


def _iso_z(when: datetime) -> str:
    return when.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def size_parts(criteria: dict) -> tuple[str, str, str] | None:
    """Normalise a size criterion to Gmail's (value, operator, unit).

    Accepts the seeded shorthand (``size="5M"``, ``sizeOperator="larger"``)
    and Gmail's own shape (``size="5"``, ``sizeOperator="s_sl"``,
    ``sizeUnit="s_smb"``); always returns Gmail's shape.
    """
    raw = str(criteria.get("size", "")).strip()
    if not raw:
        return None
    operator = str(criteria.get("sizeOperator", "larger")).strip()
    operator = {"larger": "s_sl", "smaller": "s_ss"}.get(operator, operator)
    if operator not in _SIZE_OPERATORS:
        operator = "s_sl"
    unit = str(criteria.get("sizeUnit", "")).strip()
    m = re.match(r"^(\d+(?:\.\d+)?)\s*([kmg]?b?)?$", raw, re.IGNORECASE)
    if not m:
        return None
    value, suffix = m.group(1), (m.group(2) or "").lower()
    if suffix in {"k", "kb"}:
        unit = unit or "s_skb"
    elif suffix in {"m", "mb", "g", "gb"}:
        if suffix.startswith("g"):
            value = str(float(value) * 1024)
        unit = unit or "s_smb"
    elif suffix in {"b", ""}:
        unit = unit or "s_sb"
    if unit not in _SIZE_UNITS:
        unit = "s_smb"
    if float(value) == int(float(value)):
        value = str(int(float(value)))
    return value, operator, unit


def criteria_chips(criteria: dict) -> list[str]:
    """Plain-language criteria chips for the filters/settings pages."""
    chips: list[str] = []
    if criteria.get("from"):
        chips.append(f"From {criteria['from']}")
    if criteria.get("to"):
        chips.append(f"To {criteria['to']}")
    if criteria.get("subject"):
        chips.append(f"Subject contains {criteria['subject']}")
    if criteria.get("hasTheWord"):
        chips.append(f"Has the words {criteria['hasTheWord']}")
    if criteria.get("doesNotHaveTheWord"):
        chips.append(f"Doesn't have {criteria['doesNotHaveTheWord']}")
    if criteria.get("hasAttachment"):
        chips.append("Has attachment")
    parts = size_parts(criteria)
    if parts:
        value, operator, unit = parts
        chips.append(f"{_SIZE_OPERATORS[operator]} than {value} {_SIZE_UNITS[unit][0]}")
    return chips or ["All mail"]


def action_chips(actions: dict) -> list[str]:
    """Plain-language action chips; False actions are dropped."""
    labels = {
        "shouldArchive": "Skip Inbox",
        "shouldMarkAsRead": "Mark as read",
        "shouldStar": "Star it",
        "shouldNeverSpam": "Never send to Spam",
        "shouldTrash": "Delete it",
        "shouldAlwaysMarkAsImportant": "Always mark important",
        "shouldNeverMarkAsImportant": "Never mark important",
    }
    chips: list[str] = []
    for key, text in labels.items():
        if actions.get(key):
            chips.append(text)
    if actions.get("label"):
        chips.append(f"Apply label {actions['label']}")
    if actions.get("forwardTo"):
        chips.append(f"Forward to {actions['forwardTo']}")
    if actions.get("smartLabelToApply"):
        chips.append(f"Categorize as {actions['smartLabelToApply']}")
    return chips or ["No action"]


def filter_matches(msg: dict, filt: dict) -> bool:
    """True when a message matches a filter's criteria."""
    crit = filt.get("criteria", {})
    haystack = " ".join(
        [
            msg.get("from_name", ""),
            msg.get("from_email", ""),
            msg.get("subject", ""),
            msg.get("snippet", ""),
            msg.get("body", ""),
        ]
    ).lower()
    if crit.get("from"):
        sender = f"{msg.get('from_name', '')} {msg.get('from_email', '')}".lower()
        if crit["from"].lower() not in sender:
            return False
    if crit.get("to") and crit["to"].lower() not in msg.get("to", "").lower():
        return False
    if crit.get("subject") and crit["subject"].lower() not in msg.get("subject", "").lower():
        return False
    if crit.get("hasTheWord") and crit["hasTheWord"].lower() not in haystack:
        return False
    if crit.get("doesNotHaveTheWord") and crit["doesNotHaveTheWord"].lower() in haystack:
        return False
    if crit.get("hasAttachment") and not msg.get("has_attachment"):
        return False
    parts = size_parts(crit)
    if parts:
        value, operator, unit = parts
        limit = int(float(value) * _SIZE_UNITS[unit][1])
        size = int(msg.get("size_bytes", 0))
        if operator == "s_sl" and not size > limit:
            return False
        if operator == "s_ss" and not size < limit:
            return False
    return True


def _filter_name(criteria: dict, actions: dict) -> str:
    if actions.get("label"):
        return str(actions["label"])
    if criteria.get("from"):
        return f"From {criteria['from']}"
    if criteria.get("subject"):
        return f"Subject: {criteria['subject']}"
    if criteria.get("hasTheWord"):
        return f"Contains {criteria['hasTheWord']}"
    return "Imported filter"


def parse_filters_xml(text: str) -> list[dict]:
    """Parse Gmail mailFilters.xml (or a gmail-filter-builder export).

    Namespace-agnostic: matches on local element/property names, the
    same tolerance gmail-filter-builder's importer has. Raises
    ValueError with a human message on unparseable input.
    """
    try:
        root = ET.fromstring(text)
    except ET.ParseError as exc:
        raise ValueError("That doesn't look like a Gmail filter XML file.") from exc
    entries = [el for el in root.iter() if el.tag.rsplit("}", 1)[-1] == "entry"]
    if not entries:
        raise ValueError("No filters found in that file.")
    filters: list[dict] = []
    for entry in entries:
        criteria: dict = {}
        actions: dict = {}
        labels: list[str] = []
        for prop in entry.iter():
            if prop.tag.rsplit("}", 1)[-1] != "property":
                continue
            name = prop.get("name", "")
            value = prop.get("value", "")
            if name in _CRITERIA_PROPS:
                criteria[_CRITERIA_PROPS[name]] = value
            elif name == "hasAttachment":
                criteria["hasAttachment"] = value.lower() == "true"
            elif name == "size":
                criteria["size"] = value
            elif name == "sizeOperator":
                criteria["sizeOperator"] = value
            elif name == "sizeUnit":
                criteria["sizeUnit"] = value
            elif name == "label":
                labels.append(value)
            elif name == "forwardTo":
                actions["forwardTo"] = value
            elif name == "smartLabelToApply":
                actions["smartLabelToApply"] = value
            elif name in _ACTION_BOOL_PROPS and value.lower() == "true":
                actions[name] = True
        if labels:
            actions["label"] = labels[0]
        filters.append(
            {
                "id": "",
                "name": _filter_name(criteria, actions),
                "criteria": criteria,
                "actions": actions,
            }
        )
    return filters


class Store:
    def __init__(self, path: Path | None = None):
        self.path = path or seed_path()
        doc = json.loads(self.path.read_text(encoding="utf-8"))
        self.meta = doc["meta"]
        self._seed_labels = list(doc["labels"])
        self._seed_filters = copy.deepcopy(doc["filters"])
        self._seed_messages = copy.deepcopy(doc["messages"])
        self.pending_import: list[dict] = []
        self.reset()

    def reset(self) -> None:
        """Restore messages, labels, and filters to the exact seed."""
        self.labels = list(self._seed_labels)
        self.filters = copy.deepcopy(self._seed_filters)
        self.messages = copy.deepcopy(self._seed_messages)
        self.pending_import = []
        self._shift_dates_to_today()

    def _shift_dates_to_today(self) -> None:
        dates = [d for m in self.messages if (d := _parse_iso(m.get("date", "")))]
        if not dates:
            return
        delta = timedelta(days=(date.today() - max(dates).date()).days)
        if not delta:
            return
        for msg in self.messages:
            when = _parse_iso(msg.get("date", ""))
            if when:
                msg["date"] = _iso_z(when + delta)

    def get(self, msg_id: str) -> dict | None:
        return next((m for m in self.messages if m["id"] == msg_id), None)

    def counts(self) -> dict:
        total: Counter[str] = Counter()
        unread: Counter[str] = Counter()
        for m in self.messages:
            for lab in m.get("labels", []):
                total[lab] += 1
                if not m.get("read"):
                    unread[lab] += 1
        return {
            "total": len(self.messages),
            "inbox": total.get("INBOX", 0),
            "inbox_unread": unread.get("INBOX", 0),
            "starred": sum(1 for m in self.messages if m.get("starred")),
            "sent": total.get("SENT", 0),
            "spam": total.get("SPAM", 0),
            "trash": total.get("TRASH", 0),
            "by_label": dict(total),
            "unread_by_label": dict(unread),
            "labels_count": len(set(self.labels)),
            "filters_count": len(self.filters),
        }

    def sidebar_labels(self) -> list[str]:
        """Labels carrying mail first (alpha), zero-count labels last."""
        counts = self.counts()["by_label"]
        return sorted(set(self.labels), key=lambda lab: (counts.get(lab, 0) == 0, lab.lower()))

    def label_verify(self) -> dict:
        used = {lab for m in self.messages for lab in m["labels"] if lab not in SYSTEM_LABELS}
        result = label_mod.verify(sorted(set(self.labels) | used))
        counts = self.counts()["by_label"]
        for group in result["groups"]:
            group["messages"] = sum(counts.get(n, 0) for n in group["names"])
        result["normalized_groups"] = [
            g for g in result["groups"] if g["kind"] == "normalized-only"
        ]
        result["exact_groups"] = [g for g in result["groups"] if g["kind"] != "normalized-only"]
        return result

    def rename_plan(self) -> list[dict]:
        all_labels = sorted(set(self.labels) | {lab for m in self.messages for lab in m["labels"]})
        plan = label_mod.rename_plan(all_labels)
        counts = self.counts()["by_label"]
        for row in plan:
            row["messages"] = counts.get(row["from"], 0)
        return plan

    def apply_rename(self) -> int:
        plan = self.rename_plan()
        edits = label_mod.apply_rename(self.messages, plan)
        mapping = {p["from"]: p["to"] for p in plan}
        self.labels = sorted({mapping.get(lab, lab) for lab in self.labels})
        return edits

    def apply_label(self, msg: dict, label: str) -> None:
        label = label.strip()
        if not label:
            return
        if label not in msg.setdefault("labels", []):
            msg["labels"].append(label)
        if label not in self.labels and label not in SYSTEM_LABELS:
            self.labels.append(label)

    def remove_label(self, msg: dict, label: str) -> None:
        msg["labels"] = [lab for lab in msg.get("labels", []) if lab != label]

    def filter_security(self) -> dict:
        """Same heuristics as gmail-filter-builder; findings stack."""
        high, medium = [], []
        for f in self.filters:
            crit, act = f.get("criteria", {}), f.get("actions", {})
            text = " ".join(str(v) for v in crit.values()).lower()
            if act.get("forwardTo"):
                high.append(
                    {
                        "id": f["id"],
                        "name": f["name"],
                        "why": f"Forwards mail to {act['forwardTo']}",
                    }
                )
            if not crit:
                what = (
                    "deletes it"
                    if act.get("shouldTrash")
                    else "skips the inbox for it"
                    if act.get("shouldArchive")
                    else "forwards it"
                    if act.get("forwardTo")
                    else ""
                )
                if what:
                    high.append(
                        {
                            "id": f["id"],
                            "name": f["name"],
                            "why": f"Matches all mail and {what}",
                        }
                    )
            if act.get("shouldArchive") or act.get("shouldTrash"):
                hit = next((s for s in SENSITIVE_WORDS if s in text), None)
                if hit:
                    verb = "Deletes" if act.get("shouldTrash") else "Skips the inbox for"
                    medium.append(
                        {
                            "id": f["id"],
                            "name": f["name"],
                            "why": f"{verb} mail matching '{hit}'",
                        }
                    )
            if act.get("shouldNeverSpam") and act.get("shouldArchive"):
                medium.append(
                    {
                        "id": f["id"],
                        "name": f["name"],
                        "why": "Never Spam + Skip Inbox together",
                    }
                )
        return {"high": high, "medium": medium}

    def duplicate_filters(self) -> list[list[dict]]:
        groups: dict[str, list[dict]] = defaultdict(list)
        for f in self.filters:
            key = json.dumps(
                {"c": f.get("criteria", {}), "a": f.get("actions", {})},
                sort_keys=True,
            )
            groups[key].append(f)
        return [g for g in groups.values() if len(g) > 1]

    def _next_filter_id(self) -> str:
        nums = [
            int(m.group(1))
            for f in self.filters
            if (m := re.match(r"flt-(\d+)$", str(f.get("id", ""))))
        ]
        return f"flt-{max(nums, default=0) + 1:02d}"

    def add_filter(self, filt: dict) -> dict:
        filt = copy.deepcopy(filt)
        filt["id"] = self._next_filter_id()
        if not filt.get("name"):
            filt["name"] = _filter_name(filt.get("criteria", {}), filt.get("actions", {}))
        self.filters.append(filt)
        label = filt.get("actions", {}).get("label")
        if label and label not in self.labels:
            self.labels.append(label)
        return filt

    def update_filter(self, filter_id: str, filt: dict) -> bool:
        for i, existing in enumerate(self.filters):
            if existing["id"] == filter_id:
                updated = copy.deepcopy(filt)
                updated["id"] = filter_id
                if not updated.get("name"):
                    updated["name"] = _filter_name(
                        updated.get("criteria", {}), updated.get("actions", {})
                    )
                self.filters[i] = updated
                label = updated.get("actions", {}).get("label")
                if label and label not in self.labels:
                    self.labels.append(label)
                return True
        return False

    def delete_filter(self, filter_id: str) -> bool:
        before = len(self.filters)
        self.filters = [f for f in self.filters if f["id"] != filter_id]
        return len(self.filters) != before

    def apply_filter_actions(self, msg: dict, actions: dict) -> None:
        if actions.get("label"):
            self.apply_label(msg, str(actions["label"]))
        if actions.get("shouldArchive"):
            self.remove_label(msg, "INBOX")
        if actions.get("shouldMarkAsRead"):
            msg["read"] = True
        if actions.get("shouldStar"):
            msg["starred"] = True
        if actions.get("shouldAlwaysMarkAsImportant"):
            msg["important"] = True
        if actions.get("shouldNeverMarkAsImportant"):
            msg["important"] = False
        if actions.get("shouldNeverSpam"):
            self.remove_label(msg, "SPAM")
        if actions.get("shouldTrash"):
            msg["labels"] = ["TRASH"]

    def apply_filter_to_matching(self, filt: dict) -> int:
        hits = [m for m in self.messages if filter_matches(m, filt)]
        for msg in hits:
            self.apply_filter_actions(msg, filt.get("actions", {}))
        return len(hits)

    def import_filters(self, parsed: list[dict], apply_to_matching: bool) -> tuple[int, int]:
        """Create imported filters; optionally apply to existing mail.

        Returns (created, messages_touched)."""
        touched: set[str] = set()
        for filt in parsed:
            created = self.add_filter(filt)
            if apply_to_matching:
                for msg in self.messages:
                    if filter_matches(msg, created):
                        self.apply_filter_actions(msg, created.get("actions", {}))
                        touched.add(msg["id"])
        return len(parsed), len(touched)

    def filters_xml(self) -> str:
        """Render filters as Gmail's own mailFilters.xml (Atom feed)."""

        def esc(s: object) -> str:
            return (
                str(s)
                .replace("&", "&amp;")
                .replace("<", "&lt;")
                .replace(">", "&gt;")
                .replace('"', "&quot;")
            )

        entries = []
        for f in self.filters:
            crit, act = f.get("criteria", {}), f.get("actions", {})
            props: list[tuple[str, str]] = []
            for key in ("from", "to", "subject", "hasTheWord", "doesNotHaveTheWord"):
                if crit.get(key):
                    props.append((key, str(crit[key])))
            if crit.get("hasAttachment"):
                props.append(("hasAttachment", "true"))
            parts = size_parts(crit)
            if parts:
                value, operator, unit = parts
                props.append(("size", value))
                props.append(("sizeOperator", operator))
                props.append(("sizeUnit", unit))
            if act.get("label"):
                props.append(("label", str(act["label"])))
            for key in sorted(_ACTION_BOOL_PROPS):
                if act.get(key):
                    props.append((key, "true"))
            if act.get("forwardTo"):
                props.append(("forwardTo", str(act["forwardTo"])))
            if act.get("smartLabelToApply"):
                props.append(("smartLabelToApply", str(act["smartLabelToApply"])))
            prop_lines = "\n".join(
                f'    <apps:property name="{name}" value="{esc(value)}"/>' for name, value in props
            )
            entries.append(
                "  <entry>\n"
                '    <category term="filter"/>\n'
                f"    <title>{esc(f['name'])}</title>\n"
                + (prop_lines + "\n" if prop_lines else "")
                + "  </entry>"
            )
        return (
            '<?xml version="1.0" encoding="UTF-8"?>\n'
            '<feed xmlns="http://www.w3.org/2005/Atom" '
            'xmlns:apps="http://schemas.google.com/apps/2006">\n'
            + "\n".join(entries)
            + "\n</feed>\n"
        )

    def compose(self, to: str, subject: str, body: str) -> dict:
        sent = [m for m in self.messages if "SENT" in m.get("labels", [])]
        msg = {
            "id": f"msg-sent-{len(sent) + 1:04d}",
            "thread_id": f"thread-sent-{len(sent) + 1:04d}",
            "from_name": "Demo User",
            "from_email": "demo.user@example.com",
            "to": to,
            "subject": subject or "(no subject)",
            "snippet": body[:140].replace("\n", " "),
            "body": body,
            "date": _iso_z(datetime.now(timezone.utc)),
            "read": True,
            "starred": False,
            "important": False,
            "labels": ["SENT"],
            "has_attachment": False,
            "attachment_name": None,
            "attachment_size_bytes": 0,
            "size_bytes": 2_000 + len(body.encode()) * 3,
            "category": "Primary",
        }
        self.messages.insert(0, msg)
        return msg

    def bulk(self, ids: list[str], action: str, label: str = "") -> int:
        touched = 0
        for msg_id in ids:
            msg = self.get(msg_id)
            if msg is None:
                continue
            if action == "archive":
                self.remove_label(msg, "INBOX")
            elif action == "delete":
                msg["labels"] = ["TRASH"]
            elif action == "read":
                msg["read"] = True
            elif action == "unread":
                msg["read"] = False
            elif action == "star":
                msg["starred"] = True
            elif action == "label" and label.strip():
                self.apply_label(msg, label)
            else:
                continue
            touched += 1
        return touched


__all__ = [
    "Store",
    "action_chips",
    "criteria_chips",
    "filter_matches",
    "parse_filters_xml",
    "parse_size",
    "seed_path",
    "size_parts",
]
