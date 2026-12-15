# Workflows

GitHub Actions and Dependabot configuration for this repo: what runs,
who publishes each action, and when it is used.

## `.github/workflows/test.yml` — Test

Runs on pushes to `main` and on pull requests. One job, Python
3.10 / 3.12 / 3.13 matrix (`fail-fast: false` so every leg reports):
install `.[dev]`, then the full local gate — `ruff check --no-cache`,
`ruff format --check`, `pytest -q`. There is no deploy job: this is a
local Flask demo, not a Pages site.

| Action | Vendor / link | Typical usage here |
| --- | --- | --- |
| `actions/checkout@v7` | GitHub — <https://github.com/actions/checkout> | Check out the repo at the triggering commit. |
| `actions/setup-python@v7` | GitHub (actions org) — <https://github.com/actions/setup-python> | Install the matrix Python and cache pip downloads between runs. |

## `.github/dependabot.yml` — Dependabot

Monthly, grouped updates so dependency bumps arrive as one PR per
ecosystem instead of a stream of singles:

| Ecosystem | Vendor / link | Typical usage here |
| --- | --- | --- |
| `pip` | GitHub Dependabot — <https://docs.github.com/en/code-security/dependabot> | Flask/Faker/pytest/ruff ranges in `pyproject.toml`, grouped as `python-dependencies`. |
| `github-actions` | GitHub Dependabot — <https://docs.github.com/en/code-security/dependabot> | The two actions above, grouped as `github-actions`. |
