import math
import re
from functools import wraps

from flask import redirect, render_template, session


# Fixed classroom values keep the app runnable without a market-data account.
# They are intentionally synthetic and must never be presented as live prices.
DEMO_QUOTES = {
    "AAPL": {"name": "Apple Inc.", "price": 100.00},
    "AMZN": {"name": "Amazon.com, Inc.", "price": 150.00},
    "GOOGL": {"name": "Alphabet Inc.", "price": 125.00},
    "MSFT": {"name": "Microsoft Corporation", "price": 200.00},
    "NVDA": {"name": "NVIDIA Corporation", "price": 120.00},
}


def apology(message, code=400):
    return render_template("apology.html", top=code, bottom=message), code


def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if session.get("user_id") is None:
            return redirect("/login")
        return f(*args, **kwargs)
    return decorated


def lookup(symbol):
    """Return a clearly synthetic demo quote for a supported ticker."""
    normalized = (symbol or "").strip().upper()
    if not re.fullmatch(r"[A-Z][A-Z0-9.-]{0,9}", normalized):
        return None

    quote = DEMO_QUOTES.get(normalized)
    if quote is None or not math.isfinite(quote["price"]) or quote["price"] <= 0:
        return None

    return {**quote, "symbol": normalized, "source": "demo"}


def usd(value):
    return f"${value:,.2f}"
