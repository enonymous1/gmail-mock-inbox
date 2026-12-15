"""Deterministic seed generator.

``python -m gmail_mock.seed`` (or ``gmail-mock seed``) regenerates
``data/seed.json`` from fixed seed 42. Same seed (with the pinned
Faker major version) -> byte-identical message set, so a demo is
reproducible and a test can assert exact counts. Senders are fictional
``*.example.com`` addresses, except the three tutorial-hook messages
(msg-0025..0027) whose social-notification domains are the point of
the demo; brand names are mock label/sender text only.

Layout: 27 hand-written edge-case messages first (pinned demos for
labels-verify, filters, search operators, attachments, threads),
then Faker bulk fill to exactly 400 messages.
"""

from __future__ import annotations

import json
import random
from datetime import datetime, timedelta, timezone
from pathlib import Path

SEED = 42
TOTAL_MESSAGES = 400
END = datetime(2026, 11, 15, 12, 0, tzinfo=timezone.utc)
START = datetime(2026, 8, 17, 8, 0, tzinfo=timezone.utc)
ME = "demo.user@example.com"

# 42 user labels. The squashed pairs are intentional: verify() must
# find exactly 5 normalised-only groups among them.
LABELS = [
    "Home Depot",
    "Homedepot",
    "Lowe's",
    "Lowes",
    "Harbor Freight",
    "HarborFreight",
    "Tractor Supply",
    "TractorSupply",
    "Best Buy",
    "BestBuy",
    "Costco",
    "Costco Wholesale",
    "Amazon",
    "Walmart",
    "Target",
    "Kroger",
    "CVS",
    "Walgreens",
    "Bank of America",
    "Chase",
    "Capital One",
    "American Express",
    "PayPal",
    "Venmo",
    "Netflix",
    "Spotify",
    "GitHub",
    "Google Drive",
    "Spotsylvania Schools",
    "Thornburg Middle",
    "208 Variety Store",
    "Gus' Kitchen",
    "WhenWhere",
    "Skybrush",
    "Kalshi",
    "Gemini",
    "TrueAchievements",
    "Xbox",
    "Steam",
    "Discord",
    "Reddit",
    "Newsletters",
]

FILTERS = [
    {
        "id": "flt-01",
        "name": "Amazon orders -> Amazon",
        "criteria": {"from": "orders@amazon.example.com"},
        "actions": {"label": "Amazon", "shouldArchive": False},
    },
    {
        "id": "flt-02",
        "name": "Amazon orders -> Amazon (duplicate)",
        "criteria": {"from": "orders@amazon.example.com"},
        "actions": {"label": "Amazon", "shouldArchive": False},
    },
    {
        "id": "flt-03",
        "name": "Home Depot receipts -> Home Depot",
        "criteria": {"from": "homedepot.example.com", "subject": "receipt"},
        "actions": {"label": "Home Depot", "shouldArchive": True},
    },
    {
        "id": "flt-04",
        "name": "Lowe's receipts -> Lowe's",
        "criteria": {"from": "lowes.example.com"},
        "actions": {"label": "Lowe's", "shouldArchive": True},
    },
    {
        "id": "flt-05",
        "name": "Bank statements -> never spam, star",
        "criteria": {"from": "bankofamerica.example.com"},
        "actions": {"label": "Bank of America", "shouldNeverSpam": True, "shouldStar": True},
    },
    {
        "id": "flt-06",
        "name": "Chase alerts -> Chase",
        "criteria": {"from": "chase.example.com"},
        "actions": {"label": "Chase", "shouldArchive": True},
    },
    {
        "id": "flt-07",
        "name": "Large attachments -> keep in inbox",
        "criteria": {"hasAttachment": True, "size": "5M", "sizeOperator": "larger"},
        "actions": {"label": "Google Drive", "shouldNeverSpam": True},
    },
    {
        "id": "flt-08",
        "name": "Newsletters -> skip inbox",
        "criteria": {"from": "newsletter.example.com"},
        "actions": {"label": "Newsletters", "shouldArchive": True},
    },
    {
        "id": "flt-09",
        "name": "School mail -> Thornburg Middle",
        "criteria": {"from": "spotsylvania.k12.example.com"},
        "actions": {"label": "Thornburg Middle", "shouldStar": True},
    },
    {
        "id": "flt-10",
        "name": "Store orders -> 208 Variety Store",
        "criteria": {"from": "208variety.example.com"},
        "actions": {"label": "208 Variety Store", "shouldArchive": True},
    },
    {
        "id": "flt-11",
        "name": "GitHub notifications -> GitHub",
        "criteria": {"from": "notifications@github.example.com"},
        "actions": {"label": "GitHub", "shouldArchive": True},
    },
    {
        "id": "flt-12",
        "name": "Xbox achievements -> Xbox",
        "criteria": {"from": "xbox.example.com"},
        "actions": {"label": "Xbox", "shouldArchive": True},
    },
    {
        "id": "flt-13",
        "name": "HIGH RISK: forward everything to external",
        "criteria": {},
        "actions": {"forwardTo": "outside@example.net"},
    },
    {
        "id": "flt-14",
        "name": "HIGH RISK: match-all then delete",
        "criteria": {},
        "actions": {"shouldTrash": True},
    },
    {
        "id": "flt-15",
        "name": "Password resets -> never spam + skip inbox",
        "criteria": {"subject": "password reset"},
        "actions": {"shouldNeverSpam": True, "shouldArchive": True},
    },
    {
        "id": "flt-16",
        "name": "Invoices over 1M -> keep",
        "criteria": {"subject": "invoice", "size": "1M", "sizeOperator": "larger"},
        "actions": {"label": "Bank of America", "shouldNeverSpam": True},
    },
    {
        "id": "flt-17",
        "name": "Spotify receipts -> Spotify",
        "criteria": {"from": "spotify.example.com"},
        "actions": {"label": "Spotify", "shouldArchive": True},
    },
    {
        "id": "flt-18",
        "name": "Netflix -> Netflix",
        "criteria": {"from": "netflix.example.com"},
        "actions": {"label": "Netflix", "shouldArchive": True},
    },
    {
        "id": "flt-19",
        "name": "PayPal receipts -> PayPal",
        "criteria": {"from": "paypal.example.com"},
        "actions": {"label": "PayPal", "shouldArchive": True},
    },
    {
        "id": "flt-20",
        "name": "Kalshi alerts -> Kalshi",
        "criteria": {"from": "kalshi.example.com"},
        "actions": {"label": "Kalshi", "shouldArchive": True},
    },
    {
        "id": "flt-21",
        "name": "Gemini alerts -> Gemini",
        "criteria": {"from": "gemini.example.com"},
        "actions": {"label": "Gemini", "shouldArchive": True},
    },
    {
        "id": "flt-22",
        "name": "Steam sales -> Steam",
        "criteria": {"from": "steampowered.example.com"},
        "actions": {"label": "Steam", "shouldArchive": True},
    },
    {
        "id": "flt-23",
        "name": "Discord mentions -> Discord",
        "criteria": {"from": "discord.example.com"},
        "actions": {"label": "Discord", "shouldStar": True},
    },
    {
        "id": "flt-24",
        "name": "Reddit digests -> Reddit",
        "criteria": {"from": "reddit.example.com"},
        "actions": {"label": "Reddit", "shouldArchive": True},
    },
]

ATTACHMENTS = [
    ("invoice.pdf", 1_240_000),
    ("receipt.pdf", 180_000),
    ("statement.pdf", 2_800_000),
    ("photo.jpg", 3_400_000),
    ("quote.pdf", 940_000),
    ("packing-list.pdf", 210_000),
    ("contract.pdf", 28_000_000),
    ("screenshot.png", 1_100_000),
]


def _msg(
    msg_id,
    thread_id,
    frm_name,
    frm_email,
    subject,
    body,
    when,
    labels,
    read=False,
    starred=False,
    important=False,
    attachment=None,
):
    size = 2_000 + len(body.encode()) * 3
    att_name, att_size = attachment or (None, 0)
    if att_name:
        size += att_size
    snippet = body[:140].replace("\n", " ")
    return {
        "id": msg_id,
        "thread_id": thread_id,
        "from_name": frm_name,
        "from_email": frm_email,
        "to": ME,
        "subject": subject,
        "snippet": snippet,
        "body": body,
        "date": when.astimezone(timezone.utc).isoformat().replace("+00:00", "Z"),
        "read": read,
        "starred": starred,
        "important": important,
        "labels": labels,
        "has_attachment": bool(att_name),
        "attachment_name": att_name,
        "attachment_size_bytes": att_size,
        "size_bytes": size,
        "category": "Promotions" if "Promotions" in labels else "Primary",
    }


def edge_cases() -> list[dict]:
    """27 pinned messages that the demos point at by id.

    msg-0025..0027 are the tutorial-hook messages: social notifications
    from facebookmail.com / twitter.com / linkedin.com, each carrying
    "unsubscribe" and a >10 MB attachment, so the hook search string
    ``from:(facebookmail.com OR twitter.com) has:unsubscribe -urgent
    larger:10M`` matches the first two and excludes the third (its
    subject says URGENT).
    """
    t = datetime(2026, 11, 14, 9, 0, tzinfo=timezone.utc)
    d = timedelta(days=1)
    return [
        _msg(
            "msg-0001",
            "thread-0001",
            "Home Depot Orders",
            "orders@homedepot.example.com",
            "Your receipt from Home Depot #4821",
            "Thanks for shopping. Your receipt for the 2x4 lumber and deck screws is attached. Total $84.17.",
            t,
            ["INBOX", "Home Depot"],
            attachment=("receipt.pdf", 180_000),
        ),
        _msg(
            "msg-0002",
            "thread-0001",
            "Home Depot Orders",
            "noreply@homedepot.example.com",
            "Your receipt from Homedepot #4822",
            "Same store, squashed label spelling. This message carries the Homedepot label so labels verify can find the pair.",
            t - d,
            ["INBOX", "Homedepot"],
            attachment=("receipt.pdf", 180_000),
        ),
        _msg(
            "msg-0003",
            "thread-0002",
            "Lowe's",
            "orders@lowes.example.com",
            "Order shipped: circular saw",
            "Your circular saw has shipped. Tracking number attached. Expected delivery Friday.",
            t - d,
            ["INBOX", "Lowe's"],
            read=True,
        ),
        _msg(
            "msg-0004",
            "thread-0002",
            "Lowes",
            "noreply@lowes.example.com",
            "Weekly ad: Lowes savings",
            "Squashed Lowes spelling. Weekly ad with mower deals, no attachment.",
            t - 2 * d,
            ["INBOX", "Lowes"],
            read=True,
        ),
        _msg(
            "msg-0005",
            "thread-0003",
            "Bank of America",
            "alerts@bankofamerica.example.com",
            "Your statement is ready - October 2026",
            "Your October statement is ready to view. Balance and transactions are in the attached PDF. Never share your password.",
            t - 2 * d,
            ["INBOX", "Bank of America"],
            starred=True,
            important=True,
            attachment=("statement.pdf", 2_800_000),
        ),
        _msg(
            "msg-0006",
            "thread-0004",
            "Bank of America",
            "alerts@bankofamerica.example.com",
            "Password reset requested",
            "Someone requested a password reset for your account. If this was not you, contact us. This is the sensitive-sender edge case for the filter security check.",
            t - 3 * d,
            ["INBOX", "Bank of America"],
            important=True,
        ),
        _msg(
            "msg-0007",
            "thread-0005",
            "Harbor Freight",
            "deals@harborfreight.example.com",
            "Invoice #9912 - 28 MB contract PDF",
            "Large attachment demo: the contract PDF is 28 MB, so larger:5M and has:attachment both match this message.",
            t - 3 * d,
            ["INBOX", "Harbor Freight"],
            attachment=("contract.pdf", 28_000_000),
        ),
        _msg(
            "msg-0008",
            "thread-0006",
            "Thornburg Middle",
            "akies@spotsylvania.k12.example.com",
            "Luray Caverns field trip - Nov 19",
            "Reminder: the 6th-grade Luray Caverns field trip is Thursday Nov 19, 8:45am-2:30pm. $20 cash or check, due Nov 13.",
            t - 4 * d,
            ["INBOX", "Thornburg Middle", "Spotsylvania Schools"],
            starred=True,
        ),
        _msg(
            "msg-0009",
            "thread-0007",
            "208 Variety Store",
            "orders@208variety.example.com",
            "Weekly vendor order - Gus' Kitchen",
            "Vendor order for Gus' Kitchen is ready for review. Flour, oil, and paper goods are on the list.",
            t - 4 * d,
            ["INBOX", "208 Variety Store", "Gus' Kitchen"],
            read=True,
        ),
        _msg(
            "msg-0010",
            "thread-0008",
            "GitHub",
            "notifications@github.example.com",
            "Re: skybrush PR merged",
            "Your pull request was merged. This starts a 3-message thread; the next two messages share thread-0008.",
            t - 5 * d,
            ["INBOX", "GitHub"],
            read=True,
        ),
        _msg(
            "msg-0011",
            "thread-0008",
            "GitHub",
            "notifications@github.example.com",
            "Re: skybrush PR merged",
            "Follow-up: CI is green on main. Thanks for the patch.",
            t - 5 * d,
            ["INBOX", "GitHub"],
            read=True,
        ),
        _msg(
            "msg-0012",
            "thread-0008",
            "GitHub",
            "notifications@github.example.com",
            "Re: skybrush PR merged",
            "Closing the loop: release notes drafted for v0.5.21.",
            t - 5 * d,
            ["INBOX", "GitHub"],
            read=True,
        ),
        _msg(
            "msg-0013",
            "thread-0009",
            "Amazon",
            "orders@amazon.example.com",
            "Your Amazon order has shipped",
            "Your order with the phone case and charging cable has shipped. Arrives Tuesday.",
            t - 6 * d,
            ["INBOX", "Amazon"],
        ),
        _msg(
            "msg-0014",
            "thread-0010",
            "Amazon",
            "shipment-tracking@amazon.example.com",
            "Delivered: Your Amazon order",
            "Duplicate-filter demo: flt-01 and flt-02 both match Amazon senders, so this message is the duplicate-filter example.",
            t - 6 * d,
            ["INBOX", "Amazon"],
            read=True,
        ),
        _msg(
            "msg-0015",
            "thread-0011",
            "Newsletter Weekly",
            "newsletter@example.com",
            "This week's deals, no attachment",
            "Promotions demo: a plain newsletter with no attachment and no label action beyond Newsletters.",
            t - 7 * d,
            ["INBOX", "Newsletters"],
            read=True,
        ),
        _msg(
            "msg-0016",
            "thread-0012",
            "Chase",
            "alerts@chase.example.com",
            "Low balance alert",
            "Your checking balance is below $100. This is a demo alert, not a real account.",
            t - 7 * d,
            ["INBOX", "Chase"],
            important=True,
        ),
        _msg(
            "msg-0017",
            "thread-0013",
            "Spotify",
            "noreply@spotify.example.com",
            "Your receipt from Spotify",
            "Your monthly Spotify receipt is attached. Plan: Individual, $11.99.",
            t - 8 * d,
            ["INBOX", "Spotify"],
            read=True,
            attachment=("receipt.pdf", 180_000),
        ),
        _msg(
            "msg-0018",
            "thread-0014",
            "Netflix",
            "info@netflix.example.com",
            "Your Netflix receipt",
            "Your monthly Netflix receipt. Plan: Standard, $15.49.",
            t - 8 * d,
            ["INBOX", "Netflix"],
            read=True,
        ),
        _msg(
            "msg-0019",
            "thread-0015",
            "Kalshi",
            "alerts@kalshi.example.com",
            "Market settled: demo event",
            "A demo prediction market settled. No real money, no real market - seeded data only.",
            t - 9 * d,
            ["INBOX", "Kalshi"],
            read=True,
        ),
        _msg(
            "msg-0020",
            "thread-0016",
            "Gemini",
            "alerts@gemini.example.com",
            "Sandbox trade filled (paper)",
            "A paper trade filled in the Gemini sandbox. Dry-run only, no live trading.",
            t - 9 * d,
            ["INBOX", "Gemini"],
            read=True,
        ),
        _msg(
            "msg-0021",
            "thread-0017",
            "Xbox",
            "xbox@example.com",
            "Achievement unlocked: demo hunter",
            "You unlocked a demo achievement. Gamerscore +50G in the mock data.",
            t - 10 * d,
            ["INBOX", "Xbox"],
            read=True,
        ),
        _msg(
            "msg-0022",
            "thread-0018",
            "Spammy Deals",
            "deals@spammy.example.com",
            "YOU WON!!! Claim now",
            "Spam demo: all-caps subject, urgent claim language. Lives in SPAM, not the inbox.",
            t - 10 * d,
            ["SPAM"],
            read=False,
        ),
        _msg(
            "msg-0023",
            "thread-0019",
            "Old Newsletter",
            "old@newsletter.example.com",
            "Archived: last month's digest",
            "Archived demo: no INBOX label, so it shows in All Mail but not the inbox list.",
            t - 30 * d,
            ["Newsletters"],
            read=True,
        ),
        _msg(
            "msg-0024",
            "thread-0020",
            "Deleted Draft",
            "drafts@example.com",
            "Deleted: draft you threw away",
            "Trash demo: TRASH label only, shows in Trash and All Mail.",
            t - 40 * d,
            ["TRASH"],
            read=True,
        ),
        _msg(
            "msg-0025",
            "thread-0021",
            "Facebook",
            "notifications@facebookmail.com",
            "New comment on your photo",
            "Someone commented on your photo. To stop these emails, click unsubscribe at the bottom of this message.",
            t - 1 * d,
            ["INBOX"],
            attachment=("photo.jpg", 12_000_000),
        ),
        _msg(
            "msg-0026",
            "thread-0022",
            "Twitter",
            "notifications@twitter.com",
            "Your weekly highlights",
            "Your top posts this week, plus accounts to follow. Unsubscribe any time from your notification settings.",
            t - 2 * d,
            ["INBOX"],
            attachment=("screenshot.png", 11_000_000),
        ),
        _msg(
            "msg-0027",
            "thread-0023",
            "LinkedIn",
            "notifications@linkedin.com",
            "URGENT: verify your account now",
            "This is the -urgent exclusion demo: same shape as msg-0025/0026 (unsubscribe, 12 MB attachment) but its subject says URGENT, so -urgent drops it from the hook query.",
            t - 3 * d,
            ["INBOX"],
            attachment=("photo.jpg", 12_000_000),
        ),
    ]


def generate(seed: int = SEED) -> dict:
    """Build the full seed document deterministically."""
    from faker import Faker

    fake = Faker("en_US")
    Faker.seed(seed)
    rng = random.Random(seed)

    messages = edge_cases()
    senders = [
        ("Amazon", "orders@amazon.example.com", "Amazon"),
        ("Walmart", "orders@walmart.example.com", "Walmart"),
        ("Target", "orders@target.example.com", "Target"),
        ("Costco", "orders@costco.example.com", "Costco"),
        ("Best Buy", "orders@bestbuy.example.com", "Best Buy"),
        ("Tractor Supply", "orders@tractorsupply.example.com", "Tractor Supply"),
        ("Chase", "alerts@chase.example.com", "Chase"),
        ("Capital One", "alerts@capitalone.example.com", "Capital One"),
        ("PayPal", "receipts@paypal.example.com", "PayPal"),
        ("GitHub", "notifications@github.example.com", "GitHub"),
        ("Steam", "noreply@steampowered.example.com", "Steam"),
        ("Discord", "notify@discord.example.com", "Discord"),
        ("Reddit", "digest@reddit.example.com", "Reddit"),
        ("Newsletter Weekly", "newsletter@example.com", "Newsletters"),
    ]
    subjects = [
        "Your order has shipped",
        "Your receipt is ready",
        "Weekly digest",
        "Invoice #{n}",
        "Your statement is ready",
        "Reminder: payment due",
        "New comment on your post",
        "Your weekly summary",
        "Price drop on an item you viewed",
        "Action required: verify your email",
    ]
    # Per-subject body templates: bulk mail reads like mail, not word
    # salad, when the inbox is screen-recorded. {name}/{n} fill in.
    bodies = {
        "Your order has shipped": "Good news — your order from {name} has shipped and is on its way. You can track the package from the link in this message; delivery is expected within three business days.",
        "Your receipt is ready": "Thanks for your purchase at {name}. Your receipt is ready to view, and a PDF copy is available from your account page whenever you need it for expenses or returns.",
        "Weekly digest": "Here is your weekly digest from {name}: the posts, mentions, and updates you missed since last week, gathered into one message so your inbox stays quiet the rest of the time.",
        "Invoice #{n}": "Invoice #{n} from {name} is attached for your records. The total covers the items listed in the invoice; payment terms and the due date are printed at the bottom of the first page.",
        "Your statement is ready": "Your monthly statement from {name} is ready to view online. It lists every transaction for the period, your current balance, and the minimum payment due this cycle.",
        "Reminder: payment due": "A friendly reminder from {name} that a payment is coming due soon. You can review the amount and schedule it from your account page before the due date to avoid a late fee.",
        "New comment on your post": "Someone replied to your post on {name}. Open the thread to read the full comment and respond — you can turn these notifications off in settings at any time.",
        "Your weekly summary": "Your weekly summary from {name} is ready: activity, totals, and the highlights worth a second look, plus anything that needs your attention before next week.",
        "Price drop on an item you viewed": "Good news from {name}: an item you viewed recently just dropped in price. The lower price is available while stock lasts, and the details are in the link below.",
        "Action required: verify your email": "Please verify your email address to finish setting up your {name} account. The link in this message expires soon; if you did not request it, you can safely ignore this mail.",
    }
    span = (END - START).total_seconds()
    n = TOTAL_MESSAGES - len(messages)
    for _ in range(n):
        idx = len(messages) + 1
        name, email, label = rng.choice(senders)
        # A slice of bulk mail uses Faker people so the inbox is not
        # only brand mail; the label still comes from the sender pool.
        if rng.random() < 0.25:
            name = fake.name()
            email = fake.email(domain="example.com")
        when = START + timedelta(seconds=rng.random() * span)
        subject_tpl = rng.choice(subjects)
        num = str(rng.randint(1000, 9999))
        subject = subject_tpl.replace("{n}", num)
        body = bodies[subject_tpl].replace("{name}", label).replace("{n}", num)
        labels = ["INBOX", label]
        if rng.random() < 0.12:
            # Extra user label only; Promotions is a category, not a label,
            # so it must not leak into the label list (verify counts 42).
            labels.append("Newsletters")
        attachment = rng.choice(ATTACHMENTS) if rng.random() < 0.15 else None
        messages.append(
            _msg(
                f"msg-{idx:04d}",
                f"thread-{idx:04d}",
                name,
                email,
                subject,
                body,
                when,
                labels,
                read=rng.random() < 0.65,
                starred=rng.random() < 0.06,
                important=rng.random() < 0.10,
                attachment=attachment,
            )
        )

    # Newest first is the display order; keep the file in that order.
    messages.sort(key=lambda m: m["date"], reverse=True)
    return {
        "meta": {
            "seed": seed,
            "generated": "2026-11-15",
            "total_messages": len(messages),
            "labels": len(LABELS),
            "filters": len(FILTERS),
            "note": (
                "Fictional mock data, no real mail. Senders are *.example.com "
                "except tutorial-hook msg-0025..0027 (facebookmail.com / "
                "twitter.com / linkedin.com)."
            ),
        },
        "labels": LABELS,
        "filters": FILTERS,
        "messages": messages,
    }


def main() -> Path:
    out = Path(__file__).resolve().parents[2] / "data" / "seed.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    doc = generate()
    out.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
    print(
        f"wrote {out} ({doc['meta']['total_messages']} messages, "
        f"{doc['meta']['labels']} labels, {doc['meta']['filters']} filters)"
    )
    return out


if __name__ == "__main__":
    main()
