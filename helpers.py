import math
import os
import re
from functools import wraps

import requests
from flask import redirect, render_template, session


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
    """Return a quote or None when configuration, network, or provider data is unavailable."""
    normalized = (symbol or "").strip().upper()
    api_key = os.environ.get("API_KEY", "").strip()
    if not api_key or not re.fullmatch(r"[A-Z][A-Z0-9.-]{0,9}", normalized):
        return None
    url = f"https://api.iex.cloud/v1/data/core/quote/{normalized}"
    try:
        response = requests.get(url, params={"token": api_key}, timeout=5)
        response.raise_for_status()
        data = response.json()
        if not isinstance(data, list) or not data or not isinstance(data[0], dict):
            return None
        quote = data[0]
        price = float(quote.get("latestPrice"))
        name = quote.get("companyName")
        returned_symbol = quote.get("symbol", normalized)
        if not name or not math.isfinite(price) or price <= 0:
            return None
        return {"name": str(name), "price": price, "symbol": str(returned_symbol).upper()}
    except (requests.RequestException, ValueError, TypeError, KeyError):
        return None


def usd(value):
    return f"${value:,.2f}"
