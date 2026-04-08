# Contributing

Thanks for considering a contribution. This project is small on purpose, so the contribution loop is intentionally lightweight.

## Ground rules

1. **Never commit credentials, cookies, or scraped output.** The `.gitignore` is set up to keep secrets out, but double-check `git status` before every commit. Real secrets must live outside the repo (the recommended pattern is a sibling folder like `~/x-scraper-secrets/`).
2. **Be conservative about scope.** Bug fixes and small quality improvements get merged quickly. Larger changes (new outputs, new pipelines, new auth backends) should land as a discussion or issue first so we can agree on the shape before you write a lot of code.
3. **No bundled binary data.** Sample data goes in `examples/`. Anything bigger than ~1 MB should be linked, not committed.

## Dev setup

```bash
git clone https://github.com/FelixSBuehrm/x-scraper.git
cd x-scraper
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Then follow the cookie extraction guide in [docs/cookies.md](docs/cookies.md) to populate `config/accounts/accounts.json` and `config/cookies/`.

## Running locally

```bash
python3 scripts/test_auth.py            # smoke test the cookie pool
python3 scripts/auto_rotating_scraper.py # run the bulk scrape
```

## Code style

- Plain Python 3.10+, no external linter required.
- Keep functions short. The whole scraper used to fit in one file for a reason.
- Avoid emoji decoration in log messages. The existing scripts use plain ANSI colour helpers.
- Avoid em dashes in prose, code comments, and commit messages. Use commas, colons, or parentheses instead.

## Pull requests

- One logical change per PR.
- Include a short test plan in the description (what you ran, what you expected, what you saw).
- If you change the scraper schema or the manifest format, update both the README and the example files.

## Reporting issues

When the scraper misbehaves, the most useful information is:

1. The exact command you ran.
2. The last 30 lines of the scraper log.
3. The contents of `output/bulk_progress.json` (with cookies and tokens redacted).
4. Your `twikit` version (`pip show twikit`).
