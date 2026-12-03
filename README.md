# Stock Portfolio Manager

A Flask and SQLite practice app for tracking a simulated stock portfolio. It includes account registration, quote lookup, buy/sell flows, cash balance, transaction history, and CSV export.

## Run locally

```bash
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\\Scripts\\activate
pip install -r requirements.txt
export API_KEY="your-IEX-Cloud-key"  # PowerShell: $env:API_KEY="your-key"
export SECRET_KEY="a-long-random-value"  # Set a stable value outside local demos
flask --app app run
```

The quote, buy, sell, and portfolio valuation features need a valid IEX Cloud API key and network access. They return a clear unavailable result when the provider cannot answer. The checked-in `finance.db` is retained as project data; do not store real financial or account information in this demo.

## Features

- Password-hashed accounts and server-side sessions.
- CSRF protection for every state-changing form; logout uses POST.
- Input validation for stock symbols, share counts, and cash amounts.
- Transaction history export with spreadsheet formula protection.
- Tests for account flows, session protection, helpers, and CSV export.

Run tests with `pytest -q`. GitHub Actions runs the same checks on pushes and pull requests.

This is a learning project, not financial advice or a trading service. The public source and architecture are available on GitHub; the former course deployment is offline.
