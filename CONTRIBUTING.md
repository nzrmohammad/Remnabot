# Contributing to Remnabot

Thank you for contributing to **Remnabot**! Please follow these guidelines so pull requests stay clean, secure, and easy to review.

## Local Development Setup

```bash
python -m venv venv
# Windows: .\venv\Scripts\activate  |  Linux/macOS: source venv/bin/activate
pip install -r requirements.txt
pip install pytest pytest-asyncio ruff bandit
npm ci
```

## Coding Standards
- **Python 3.12+ / Strict Async**: Never use blocking I/O (`time.sleep`, `requests`, sync `open()` on large files) inside async handlers/workers.
- **DRY & Clean Separation**: Keep HTML semantic, CSS in `bot/web/static/css/`, and JS in `bot/web/static/js/`. Do not interpolate dynamic Tailwind class names; always rebuild minified assets with `npm run build:assets`.
- **Security & Financial Safety**: Use parameterized SQLAlchemy queries, atomic DB transactions for wallet/order credits, and never log secrets or return raw stack traces to clients.

## Verification Before Opening a PR

Run all checks locally before pushing:

```bash
npm run build:assets
npm run test:js
for f in bot/web/static/js/*.js; do node --check "$f"; done
ruff check bot/ alembic/ tests/
bandit -r bot/ -ll -q -x bot/web/static/
pytest tests/ -q
```
