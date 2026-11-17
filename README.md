# gmail-mock-inbox

Seeded, local-only Gmail-like inbox for demos, training, and UI work —
no real mail, no Google account, nothing leaves your machine.

## Why this instead of a fresh Gmail account

A fresh Gmail account has no history, so there is nothing to filter,
label, search, or archive. This mock ships with content already in it:

- **400 messages** (seed 42, deterministic — same seed, same inbox)
- **42 labels**, including 5 squashed-spelling pairs (`Homedepot` vs
  `Home Depot`, `Lowes` vs `Lowe's`, `HarborFreight`, `TractorSupply`,
  `BestBuy`) for a `labels verify` / rename demo
- **24 filters**, including a duplicate pair, a forward-to-external
  filter, and a match-all-delete filter for the security check
- **24 pinned edge-case messages** (`msg-0001`–`msg-0024`): large
  28 MB attachment, password-reset / bank-statement sensitive mail,
  a 3-message thread, spam, trash, and an archived message

All senders are fictional `*.example.com` addresses.

## Run

```bash
pip install -e ".[dev]"
gmail-mock serve
# http://127.0.0.1:5000/
```

Or without installing:

```bash
PYTHONPATH=src python -m gmail_mock.app serve
```

## Demo paths

| What to show | Where / how |
| --- | --- |
| Search operators | Search bar: `from:amazon.example.com`, `has:attachment larger:5M`, `label:"Home Depot"`, `is:unread`, `after:2026-10-01`, `"quoted phrase"`, `-from:x`, `OR`, `from:(a OR b)` — the tutorial hook query `from:(facebookmail.com OR twitter.com) has:unsubscribe -urgent larger:10M` matches the pinned msg-0025/0026 and excludes msg-0027 (URGENT) |
| Labels verify + rename | `/labels` — 5 normalised-only groups, apply the rename plan in-memory, Reset restores the seed |
| Filters + security check | `/filters` — High/Medium findings, duplicate filters, Download `mailFilters.xml` (Gmail's own import format) |
| Archive / star / read / delete | Open any message, use the buttons; Reset restores |
| API | `GET /api/search?q=from:amazon.example.com` |

## Regenerate the seed

```bash
gmail-mock seed
# rewrites data/seed.json from seed 42; byte-identical every run
```

## Tests

```bash
pytest -q
```

Covers the search parser (operators, negation, OR, sizes, dates),
label normalisation / verify / rename, seed counts (400 / 42 / 24,
5 rename pairs), and the Flask routes via the test client.

## Stack

Flask + Jinja2, stdlib + Faker (seed generation only). Dense,
full-width desktop UI with system-aware light/dark theming
(`prefers-color-scheme`, `<meta name="color-scheme" content="light dark">`).
State is in-memory; the seed file on disk is never written by the app.

## License

MIT
