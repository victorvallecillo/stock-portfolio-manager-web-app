# Stock Portfolio Manager

A Flask and SQLite practice app for a simulated stock portfolio. Register, look up supported sample tickers, buy and sell simulated shares, add practice cash, review transaction history, and export it as CSV.

## Run locally

```bash
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\\Scripts\\activate
pip install -r requirements.txt
export SECRET_KEY="a-long-random-value"  # PowerShell: $env:SECRET_KEY="a-long-random-value"
flask --app app run
```

Open http://127.0.0.1:5000 and create a demo account. The supported sample symbols are `AAPL`, `AMZN`, `GOOGL`, `MSFT`, and `NVDA`. Their fixed sample prices make the buy/sell flow work without a market-data API account. **These values are fictional examples, not live or historical market data.** All balances and trades are simulated; do not enter real financial or account information.

## Features

- Account registration and password-hashed credentials.
- CSRF protection for state-changing forms and POST-only logout.
- Input validation and atomic buy/sell transactions.
- Per-user transaction history with CSV formula-injection protection.
- Tests for account flows, security checks, sample quotes, trades, and CSV export.

Run tests with `pytest -q`. GitHub Actions runs the same checks on pushes and pull requests.

This is an educational project, not financial advice or a trading service. The former course deployment is offline; run the project locally to try the interface.
