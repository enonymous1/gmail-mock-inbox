# AGENTS.md

Seeded mock Gmail (Flask + Jinja2) for demos and training: 400
fictional messages, 42 labels, 24 filters, in-memory state, Reset
restores the seed exactly. The local app is the full interactive
product; the GitHub Pages site is the same seed frozen read-only by
CI (`demo/freeze_demo.py`, `DEMO_READONLY` mode). No real mail, no
Google account; the only thing that leaves the machine is the frozen
fictional demo.

## Commands

- Install: `pip install -e ".[dev]"` (Python >= 3.10; Flask runtime,
  Faker/pytest/ruff dev-only)
- Dev/run: `gmail-mock serve` (127.0.0.1:5000, next free port if taken)
  or `PYTHONPATH=src python -m gmail_mock.app serve`
- Test: `pytest -q` plus `node --test tests/js/test_search.test.js`
- Lint/format: `ruff check --no-cache src tests demo` and
  `ruff format --check src tests demo`
- Freeze demo: `python demo/freeze_demo.py --out _site`
- Regenerate seed: `gmail-mock seed` (rewrites `data/seed.json`)

Done means: ruff check + ruff format --check + full pytest pass on the
exact tree being delivered, reported with real numbers. Never claim a
gate passed without running it.

## Boundaries

Always:
- Keep all data fictional. Hook messages msg-0025..0027 use
  facebookmail/twitter/linkedin domains on purpose; everything else is
  `*.example.com`. Never add real addresses, names, or mail.
- Reset must restore messages, labels, AND filters exactly — the
  rename→reset and import→reset paths are regression-tested; keep
  them that way.
- Filter XML export/import stays Gmail-shaped (numeric size +
  `s_sl`/`s_ss` + `s_sb`/`s_skb`/`s_smb`), matching
  gmail-filter-builder's format so the round trip demos honestly.
- Seed counts are asserted (400/397 inbox/42 labels/24 filters/27
  edge cases, 5 rename pairs). Changing seed content means updating
  counts, README, and tests together, then regenerating the seed.
- Shipped CSS/JS carries `?v=<version>` via `asset_url()`; bump
  `__version__` and `pyproject.toml` together.

Ask first:
- Adding a dependency, changing the seed's shape/counts, or widening
  the mock toward real Gmail behaviour beyond demo scope.
- Anything that would make the interactive app reachable beyond
  localhost, or add mutation surface to the frozen demo.

Never:
- Write to `data/seed.json` from the web app; it is read-only seed
  state. Regeneration is the `seed` command only.
- Weaken the guard tests (cache-busting, contrast AA, external-link
  rule, screenshot manifest, reset/import round trips, frozen-demo
  no-mutation/banner/link guards) to go green.
- Ship a frozen page with a dead control: demo mode removes mutation
  controls, it never disables-and-leaves them.
- Commit secrets, `.env` files, caches, or `*.egg-info`.

## Further context

- `README.md` — demo paths and counts; keep truthful when behaviour
  changes.
- `docs/workflows.md` — read before touching CI or Dependabot.
- `screenshots/manifest.json` — device/viewport record for the README
  shots; re-shoot and update it when the UI changes visibly.
