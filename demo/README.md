# Read-only frozen demo

`freeze_demo.py` renders the seeded mock inbox to static HTML for
GitHub Pages: inbox and label pagination, every message page, labels,
filters, settings, the filter export XML, a 404 page, and a
client-side search page over `search-index.json`.

The app runs in `DEMO_READONLY` mode for the freeze: mutation controls
(compose, star, archive, delete, bulk, label apply, filter edit,
import, reset) are removed from the templates, POST routes refuse,
and opening a message does not mark it read. Every page carries the
read-only banner with the build date, because seed dates shift to
today at load and frozen dates are as of the build.

Links are rewritten relative, so the output works under the
`/gmail-mock-inbox/` Pages subpath and from plain local serving. An
internal link with no frozen target fails the freeze.

Local check:

```bash
pip install -e ".[dev]"
python demo/freeze_demo.py --out _site
python -m http.server --directory _site 8000
```

Guard tests: `pytest -q tests/test_demo_freeze.py` plus
`node --test tests/js/test_search.test.js`. CI deploys via
`.github/workflows/pages.yml` (validate, build, deploy split).
