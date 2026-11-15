"""Label normalisation and verify/rename logic.

Mirrors gmail-forensic-toolkit's `labels verify` idea at mock scale:
labels that differ only by case, spaces, apostrophes or hyphens are the
same label spelled twice (e.g. ``Homedepot`` vs ``Home Depot``,
``Lowes`` vs ``Lowe's``). The verify report groups labels by their
normalised form so a demo can show exact matches, normalised-only
pairs, and singletons — and propose a rename plan that folds the
squashed spelling into the canonical one.
"""
from __future__ import annotations

import re
from collections import Counter, defaultdict

_STRIP_RE = re.compile(r"[^a-z0-9]")


def normalize(name: str) -> str:
    """Fold a label to its comparison form: lower, alphanumerics only."""
    return _STRIP_RE.sub("", name.lower())


def canonical_name(names: list[str]) -> str:
    """Pick the canonical spelling: most common, then longest, then first.

    Longest wins ties because the canonical form is usually the spaced /
    punctuated one (``Home Depot`` beats ``Homedepot``).
    """
    counts = Counter(names)
    return sorted(names, key=lambda n: (-counts[n], -len(n), n))[0]


def verify(labels: list[str]) -> dict:
    """Group labels by normalised form.

    Returns {"groups": [...], "exact": n, "normalized_only": n,
    "singletons": n} where each group is {"normalized": str,
    "names": [...], "kind": "exact" | "normalized-only" | "singleton"}.
    Exact groups have a single distinct spelling; normalised-only groups
    have 2+ spellings for one normalised form.
    """
    by_norm: dict[str, list[str]] = defaultdict(list)
    for name in labels:
        by_norm[normalize(name)].append(name)
    groups = []
    for norm in sorted(by_norm):
        names = sorted(set(by_norm[norm]))
        kind = "singleton" if len(names) == 1 else "normalized-only"
        groups.append({"normalized": norm, "names": names, "kind": kind,
                       "count": len(by_norm[norm])})
    return {
        "groups": groups,
        "exact": sum(1 for g in groups if g["kind"] == "singleton"),
        "normalized_only": sum(1 for g in groups if g["kind"] == "normalized-only"),
        "singletons": sum(1 for g in groups if g["kind"] == "singleton"),
        "total": len(labels),
    }


def rename_plan(labels: list[str]) -> list[dict]:
    """One rename per squashed spelling: {from, to, normalized}."""
    plan = []
    for group in verify(labels)["groups"]:
        if group["kind"] != "normalized-only":
            continue
        canon = canonical_name(group["names"])
        for name in group["names"]:
            if name != canon:
                plan.append({"from": name, "to": canon,
                             "normalized": group["normalized"]})
    return sorted(plan, key=lambda p: p["from"].lower())


def apply_rename(messages: list[dict], plan: list[dict]) -> int:
    """Fold squashed labels into canonical ones in-place. Returns edits."""
    mapping = {p["from"]: p["to"] for p in plan}
    edits = 0
    for msg in messages:
        new_labels: list[str] = []
        for lab in msg.get("labels", []):
            new = mapping.get(lab, lab)
            if new != lab:
                edits += 1
            if new not in new_labels:
                new_labels.append(new)
        msg["labels"] = new_labels
    return edits
