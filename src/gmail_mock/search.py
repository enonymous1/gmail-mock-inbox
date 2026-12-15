"""Gmail search-operator parser and matcher for the mock inbox.

Supports the operators the demos need (and that gmail-filter-builder
previews): from:, to:, subject:, label:, in:, is:, has:attachment,
larger:, smaller:, after:, before:, bare terms (AND), "quoted phrases",
- negation, OR between groups, and parenthesised alternatives
from:(facebookmail.com OR twitter.com). has:<word> matches the word
in the message (mock semantics: Gmail has no has:unsubscribe operator).

Messages are plain dicts as stored in data/seed.json. No Gmail API here.
"""

from __future__ import annotations

import re
from datetime import date

_SIZE_RE = re.compile(r"^(\d+(?:\.\d+)?)\s*([kmg]?b?)?$", re.IGNORECASE)
# One token is field:(a OR b), field:"quoted value", (a OR b),
# "quoted phrase", or a bare word. The field:(...) and field:"..."
# alternatives must come first, or from:(facebookmail.com OR
# twitter.com) splits into from:(facebookmail.com + OR + twitter.com)
# and matches nothing.
_TOKEN_RE = re.compile(r'[A-Za-z]+:\([^)]*\)|\([^)]*\)|[A-Za-z]+:"[^"]+"|"[^"]+"|\S+')
_FIELD_PAREN_RE = re.compile(r"^([A-Za-z]+):\((.*)\)$")
_FIELD_QUOTED_RE = re.compile(r'^([A-Za-z]+):"(.*)"$')
_OR_SPLIT_RE = re.compile(r"\s+OR\s+|\s+", re.IGNORECASE)


def parse_size(value: str) -> int | None:
    """Parse '5M', '500K', '1024' into bytes. None when unparseable."""
    m = _SIZE_RE.match(value.strip())
    if not m:
        return None
    num = float(m.group(1))
    unit = (m.group(2) or "").lower()
    mult = {
        "": 1,
        "b": 1,
        "k": 1024,
        "kb": 1024,
        "m": 1024**2,
        "mb": 1024**2,
        "g": 1024**3,
        "gb": 1024**3,
    }[unit]
    return int(num * mult)


def _parse_date(value: str) -> date | None:
    try:
        y, m, d = (int(p) for p in value.strip().split("-", 2))
        return date(y, m, d)
    except (ValueError, TypeError):
        return None


class Clause:
    __slots__ = ("field", "value", "negated", "alts")

    def __init__(
        self, field: str, value: str, negated: bool = False, alts: tuple[str, ...] | None = None
    ):
        self.field = field
        self.value = value
        self.negated = negated
        # Parenthesised alternatives, e.g. from:(a OR b): any one matches.
        self.alts = alts

    def __repr__(self) -> str:  # pragma: no cover - debugging aid
        return f"Clause({self.field}={self.value!r}{' -' if self.negated else ''})"


def _split_alts(inner: str) -> tuple[str, ...]:
    """Split '(a OR b c)' into alternatives. Gmail treats space inside
    parens as OR, so both separators mean 'any of these'."""
    return tuple(p for p in _OR_SPLIT_RE.split(inner.strip()) if p)


def parse_query(query: str) -> list[list[Clause]]:
    """Parse a query into OR-groups of AND-clauses.

    Returns a list of groups; a message matches when it matches every
    clause in at least one group. Empty query -> [[]] (match all).
    """
    groups: list[list[Clause]] = [[]]
    for tok in _TOKEN_RE.findall(query or ""):
        if tok.upper() == "OR":
            groups.append([])
            continue
        negated = tok.startswith("-")
        if negated:
            tok = tok[1:]
            if not tok:
                continue
        m = _FIELD_PAREN_RE.match(tok)
        if m and m.group(1).lower() in {"from", "to", "subject", "has"}:
            field = m.group(1).lower()
            alts = _split_alts(m.group(2))
            groups[-1].append(Clause(field, m.group(2), negated, alts=alts))
            continue
        if len(tok) >= 2 and tok.startswith("(") and tok.endswith(")"):
            groups[-1].append(Clause("text", tok[1:-1], negated, alts=_split_alts(tok[1:-1])))
            continue
        m = _FIELD_QUOTED_RE.match(tok)
        if m and m.group(1).lower() in {"from", "to", "subject", "label"}:
            groups[-1].append(Clause(m.group(1).lower(), m.group(2), negated))
            continue
        if len(tok) >= 2 and tok.startswith('"') and tok.endswith('"'):
            groups[-1].append(Clause("text", tok[1:-1], negated))
            continue
        if ":" in tok:
            field, value = tok.split(":", 1)
            field = field.lower()
            if field in {
                "from",
                "to",
                "subject",
                "label",
                "in",
                "is",
                "has",
                "larger",
                "smaller",
                "after",
                "before",
            }:
                groups[-1].append(Clause(field, value, negated))
                continue
        groups[-1].append(Clause("text", tok, negated))
    # Drop empty trailing groups left by a trailing OR.
    return [g for g in groups if g] or [[]]


def _haystack(msg: dict) -> str:
    return " ".join(
        [
            msg.get("from_name", ""),
            msg.get("from_email", ""),
            msg.get("subject", ""),
            msg.get("snippet", ""),
            msg.get("body", ""),
        ]
    ).lower()


def _field_text(msg: dict, field: str) -> str:
    if field == "from":
        return (msg.get("from_name", "") + " " + msg.get("from_email", "")).lower()
    if field == "to":
        return msg.get("to", "").lower()
    if field == "subject":
        return msg.get("subject", "").lower()
    if field == "has":
        # has:(word) searches the message words; has:attachment is separate.
        return _haystack(msg)
    return _haystack(msg)


def _clause_matches(msg: dict, clause: Clause) -> bool:
    v = clause.value.lower()
    if clause.alts:
        hay = _field_text(msg, clause.field)
        return any(alt.lower() in hay for alt in clause.alts)
    if clause.field == "text":
        return v in _haystack(msg)
    if clause.field == "from":
        return v in (msg.get("from_name", "") + " " + msg.get("from_email", "")).lower()
    if clause.field == "to":
        return v in msg.get("to", "").lower()
    if clause.field == "subject":
        return v in msg.get("subject", "").lower()
    if clause.field == "label":
        return any(v == lab.lower() for lab in msg.get("labels", []))
    if clause.field == "in":
        if v == "inbox":
            return "INBOX" in msg.get("labels", [])
        if v == "starred":
            return bool(msg.get("starred"))
        if v == "sent":
            return "SENT" in msg.get("labels", [])
        if v == "spam":
            return "SPAM" in msg.get("labels", [])
        if v == "trash":
            return "TRASH" in msg.get("labels", [])
        if v in {"all", "allmail"}:
            return True
        return False
    if clause.field == "is":
        if v == "read":
            return bool(msg.get("read"))
        if v == "unread":
            return not msg.get("read")
        if v == "starred":
            return bool(msg.get("starred"))
        if v == "important":
            return bool(msg.get("important"))
        return False
    if clause.field == "has":
        if v == "attachment":
            return bool(msg.get("has_attachment"))
        # Mock semantics: has:<word> means the word appears in the
        # message (Gmail has no has:unsubscribe operator; the word form
        # is what the tutorial's hook string really needs to match).
        return v in _haystack(msg)
    if clause.field in {"larger", "smaller"}:
        limit = parse_size(clause.value)
        if limit is None:
            return False
        size = int(msg.get("size_bytes", 0))
        return size > limit if clause.field == "larger" else size < limit
    if clause.field in {"after", "before"}:
        when = _parse_date(clause.value)
        if when is None:
            return False
        try:
            msg_date = date.fromisoformat(msg.get("date", "")[:10])
        except ValueError:
            return False
        return msg_date > when if clause.field == "after" else msg_date < when
    return False


def matches(msg: dict, query: str) -> bool:
    """True when msg satisfies the Gmail-style query string."""
    if not (query or "").strip():
        return True
    for group in parse_query(query):
        ok = True
        for clause in group:
            hit = _clause_matches(msg, clause)
            if clause.negated:
                hit = not hit
            if not hit:
                ok = False
                break
        if ok:
            return True
    return False


def search(messages: list[dict], query: str) -> list[dict]:
    """Filter messages by query, newest first."""
    out = [m for m in messages if matches(m, query)]
    out.sort(key=lambda m: m.get("date", ""), reverse=True)
    return out
