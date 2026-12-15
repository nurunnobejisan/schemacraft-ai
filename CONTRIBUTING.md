# Contributing to SchemaCraft AI

Thanks for taking a look at SchemaCraft AI. This is a small, single-maintainer
project, so a little structure goes a long way.

## Ground rules

1. **Never fabricate structured data.** Builders may only emit prices, ratings,
   reviews, dates, or addresses that were actually found on the crawled page.
   Missing knowledge belongs in `needs_input` — not in the JSON-LD.
2. **Deterministic first, AI second.** The classifier and generator must keep
   working with no API keys configured.
3. **Crawlers must stay polite.** Respect `robots.txt`, keep concurrency low, and
   never bypass rate limits.
4. **No new runtime dependency without a reason.** `requirements.txt` should stay
   short; prefer the standard library and existing packages.

## Local setup

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

uvicorn app:app --reload          # http://127.0.0.1:8000
```

## Checks before opening a pull request

```bash
pytest -v                                   # full suite
python -m compileall -q app.py engine tests # import/syntax check
node --check static/landing.js              # frontend syntax
```

CI runs the same commands on Python 3.10, 3.11 and 3.12; a pull request that
skips them will normally be asked to re-run.

## Pull request style

- One concern per pull request, with a short imperative title
  (`fix(crawler): follow sitemap indexes`).
- Explain **why** in the description, and paste the command you ran to verify.
- New behaviour needs a test in `tests/`. Bug fixes get a regression test.
- Touch `docs`/`README.md` when a public surface (`/api/...`, a CLI flag, a builder
  type) changes.

## Reporting bugs

Open an issue with the URL shape you crawled (redact the client), the exact
command, what you expected, and what you got. Security problems go through
[`SECURITY.md`](SECURITY.md) instead.

## Code of conduct

Be civil and assume good faith. Harassment or dismissive behaviour in issues,
reviews or discussions is not tolerated.
