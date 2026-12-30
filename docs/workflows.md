# Workflows

GitHub Actions and Dependabot configuration for this repo: what runs,
who publishes each action, and when it is used.

## `.github/workflows/test.yml` — Test

Runs on pushes to `main` and on pull requests. One job, Python
3.10 / 3.12 / 3.13 matrix (`fail-fast: false` so every leg reports):
install `.[dev]`, then the full local gate: `ruff check --no-cache`,
`ruff format --check`, `pytest -q`, plus the Node search tests.

| Action | Vendor / link | Typical usage here |
| --- | --- | --- |
| `actions/checkout@v7` | GitHub: <https://github.com/actions/checkout> | Check out the repo at the triggering commit. |
| `actions/setup-python@v7` | GitHub (actions org) — <https://github.com/actions/setup-python> | Install the matrix Python and cache pip downloads between runs. |
| `actions/setup-node@v7` | GitHub (actions org): <https://github.com/actions/setup-node> | Install Node 24 for the frozen-demo search tests (`node --test`). |

## `.github/workflows/pages.yml`: Pages

Runs on pushes to `main` and on manual dispatch. Validate / build /
deploy split: validate lints `demo/` and runs the freeze guard tests,
build freezes the read-only demo (`demo/freeze_demo.py --out _site`)
and uploads the Pages artifact, deploy publishes it. The full
interactive app stays local; only the frozen read-only demo deploys.
Pages source must be set to GitHub Actions in repo settings.

| Action | Vendor / link | Typical usage here |
| --- | --- | --- |
| `actions/checkout@v7` | GitHub: <https://github.com/actions/checkout> | Check out the repo at the triggering commit. |
| `actions/setup-python@v7` | GitHub (actions org): <https://github.com/actions/setup-python> | Install Python 3.13 for the freeze. |
| `actions/configure-pages@v6` | GitHub: <https://github.com/actions/configure-pages> | Configure the Pages deployment for the artifact upload. |
| `actions/upload-pages-artifact@v5` | GitHub: <https://github.com/actions/upload-pages-artifact> | Upload the frozen `_site` as the Pages artifact. |
| `actions/deploy-pages@v5` | GitHub: <https://github.com/actions/deploy-pages> | Deploy the artifact; the only job with `pages: write` and `id-token: write`. |

## `.github/dependabot.yml` — Dependabot

Monthly, grouped updates so dependency bumps arrive as one PR per
ecosystem instead of a stream of singles:

| Ecosystem | Vendor / link | Typical usage here |
| --- | --- | --- |
| `pip` | GitHub Dependabot — <https://docs.github.com/en/code-security/dependabot> | Flask/Faker/pytest/ruff ranges in `pyproject.toml`, grouped as `python-dependencies`. |
| `github-actions` | GitHub Dependabot: <https://docs.github.com/en/code-security/dependabot> | The actions above, grouped as `github-actions`. |
