# gmail-mock-inbox

[![Test](https://github.com/enonymous1/gmail-mock-inbox/actions/workflows/test.yml/badge.svg)](https://github.com/enonymous1/gmail-mock-inbox/actions/workflows/test.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Python](https://img.shields.io/badge/python-%3E%3D3.10-blue.svg)](pyproject.toml)

Seeded Gmail-like inbox for demos, training, and UI work: no real
mail, no Google account.

**Live read-only demo:** <https://enonymous1.github.io/gmail-mock-inbox/>
(fictional seeded data frozen to static pages; compose, archive,
labels, filters, and reset need the local app below).

![Mock inbox, desktop light theme](screenshots/inbox-light.png)

## Why this instead of a fresh Gmail account

A fresh Gmail account has no history, so there is nothing to filter,
label, search, or archive. This mock ships with content already in it:

- **400 messages** (seed 42, deterministic — same seed, same inbox;
  dates shift at load so the newest mail is always today)
- **42 labels**, including 5 squashed-spelling pairs (`Homedepot` vs
  `Home Depot`, `Lowes` vs `Lowe's`, `HarborFreight`, `TractorSupply`,
  `BestBuy`) for a `labels verify` / rename demo
- **24 filters**, including a duplicate pair, a forward-to-external
  filter, and a match-all-delete filter for the security check
- **27 pinned edge-case messages** (`msg-0001`–`msg-0027`): large
  28 MB attachment, password-reset / bank-statement sensitive mail,
  a 3-message thread, spam, trash, an archived message, and the
  tutorial-hook social notifications (msg-0025–0027)

All data is fictional. Senders are `*.example.com` addresses, except
the three hook messages, whose `@facebookmail.com` / `@twitter.com` /
`@linkedin.com` domains are the point of that demo. Nothing here is
real mail.

## Screenshots

Desktop inbox, light and dark (Light/Dark/Auto control, Auto default
following the OS):

| Light | Dark |
| --- | --- |
| ![Mock inbox, desktop light theme](screenshots/inbox-light.png) | ![Mock inbox, desktop dark theme](screenshots/inbox-dark.png) |

Settings → Filters and Blocked Addresses (mock) with the filter
import round trip, light and dark:

| Light | Dark |
| --- | --- |
| ![Settings filters and import page, desktop light theme](screenshots/settings-light.png) | ![Settings filters and import page, desktop dark theme](screenshots/settings-dark.png) |

Mobile inbox, light and dark (headless Chrome at a Pixel 7 viewport, not a real device):

| Light | Dark |
| --- | --- |
| ![Mock inbox, mobile light theme, Pixel 7 viewport emulation](screenshots/inbox-mobile-light.png) | ![Mock inbox, mobile dark theme, Pixel 7 viewport emulation](screenshots/inbox-mobile-dark.png) |

Device/viewport record for every shot:
[screenshots/manifest.json](screenshots/manifest.json).

## Run

```bash
pip install -e ".[dev]"
gmail-mock serve
# http://127.0.0.1:5000/  (next free port if 5000 is taken)
```

Or without installing:

```bash
PYTHONPATH=src python -m gmail_mock.app serve
```

The local app is the full interactive product. The Pages demo is the
same seed frozen read-only by CI (`demo/freeze_demo.py`, see
[demo/README.md](demo/README.md)): browse, labels, filters, settings,
export download, and client-side search work; anything that mutates
state is removed and labelled, never a dead button.

State is in-memory only. **Reset demo** (top right) restores the seed
exactly — messages, labels, and filters, including anything imported
or composed during the session.

## Demo paths

| What to show | Where / how |
| --- | --- |
| Search operators | Search bar: `from:amazon.example.com`, `has:attachment larger:5M`, `label:"Home Depot"`, `is:unread`, `after:2026-10-01`, `"quoted phrase"`, `-from:x`, `OR`, `from:(a OR b)` — the tutorial hook query `from:(facebookmail.com OR twitter.com) has:unsubscribe -urgent larger:10M` matches the pinned msg-0025/0026 and excludes msg-0027 (URGENT) |
| Labels verify + rename | `/labels` — 5 normalised-only groups with message counts, apply the rename plan in-memory, Reset restores the seed |
| Filters + security check | `/filters` — High/Medium findings linked to their filter rows, duplicate filters, plain-language criteria/actions, edit/delete, Download `mailFilters.xml` (Gmail's own import format) |
| Settings / import round trip | `/settings/filters` — mock of Gmail's Settings → Filters and Blocked Addresses: import a `gmail-filters.xml` from gmail-filter-builder, review what would be created, tick "Also apply filter to matching conversations", Create filters |
| Create filter from search | Search, then **Create filter from search** — criteria pre-filled from the query, optional apply-to-matching |
| Bulk actions + labels | Inbox checkboxes: archive / mark read / delete / apply label in bulk; per-message label apply/remove |
| Compose | **Compose** saves to Sent in the mock (`in:sent` works); nothing is sent |
| Archive / star / read / delete | List stars are clickable; opening a message marks it read; Reset restores |
| API | `GET /api/search?q=from:amazon.example.com` |

## Regenerate the seed

```bash
gmail-mock seed
# rewrites data/seed.json from seed 42; byte-identical with the pinned Faker
```

## Tests

```bash
pytest -q
node --test tests/js/test_search.test.js
ruff check --no-cache src tests demo
ruff format --check src tests demo
```

Covers the search parser (operators, negation, OR, sizes, dates),
label normalisation / verify / rename, seed counts (400 / 42 / 24,
5 rename pairs), the Flask routes via the test client, reset/import
round trips, the frozen demo (no POST forms or mutation endpoints,
banner on every page, every internal link resolves, search index
complete), the demo search JS, and guard tests (cache-busting, AA
contrast, external links, screenshot manifest). CI runs the same gate
on Python 3.10 / 3.12 / 3.13 and deploys the demo to Pages: see
[docs/workflows.md](docs/workflows.md).

## Stack

Flask + Jinja2, stdlib + Faker (seed generation only). Dense,
full-width desktop UI, responsive down to phone widths, with
Light/Dark/Auto theming (bare top-bar icon, Auto default following
the OS, stored mode), one warm-paper/red palette, styled scrollbars,
and `?v=` cache-busting on shipped CSS/JS. The seed file on disk is
never written by the app.

## License

MIT
