import csv
import hmac
import io
import math
import os
import secrets
import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path
from flask import Flask, Response, abort, flash, redirect, render_template, request, session
from flask_session import Session
from werkzeug.security import check_password_hash, generate_password_hash

from werkzeug.exceptions import default_exceptions, HTTPException

from helpers import apology, login_required, lookup, usd


class Database:
    """Small SQLite helper with dict rows and explicit transaction support."""
    def __init__(self, path):
        self.path = Path(path)
        if not self.path.exists():
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with closing(sqlite3.connect(self.path)) as connection:
                connection.executescript(Path(__file__).with_name("schema.sql").read_text())

    def execute(self, statement, *parameters):
        with closing(sqlite3.connect(self.path, timeout=5)) as connection:
            connection.row_factory = sqlite3.Row
            connection.execute("PRAGMA foreign_keys = ON")
            with connection:
                cursor = connection.execute(statement, parameters)
                if cursor.description:
                    return [dict(row) for row in cursor.fetchall()]
                return cursor.lastrowid or cursor.rowcount

    @contextmanager
    def transaction(self):
        with closing(sqlite3.connect(self.path, timeout=5)) as connection:
            connection.row_factory = sqlite3.Row
            connection.execute("PRAGMA foreign_keys = ON")
            try:
                connection.execute("BEGIN IMMEDIATE")
                yield connection
                connection.commit()
            except BaseException:
                connection.rollback()
                raise


class InsufficientCash(Exception):
    pass


class InsufficientShares(Exception):
    pass


app = Flask(__name__)
app.config.update(
    SECRET_KEY=os.environ.get("SECRET_KEY") or secrets.token_hex(32),
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.environ.get("COOKIE_SECURE", "0") == "1",
    MAX_CONTENT_LENGTH=16 * 1024,
)


@app.before_request
def protect_state_changes():
    if request.method == "POST":
        expected = session.get("csrf_token", "")
        provided = request.form.get("csrf_token", "") or request.headers.get("X-CSRF-Token", "")
        if not expected or not provided or not hmac.compare_digest(expected, provided):
            abort(400, description="The form expired. Reload the page and try again.")


@app.context_processor
def csrf_context():
    def csrf_token():
        token = session.get("csrf_token")
        if token is None:
            token = secrets.token_urlsafe(32)
            session["csrf_token"] = token
        return token
    return {"csrf_token": csrf_token}

app.jinja_env.filters["usd"] = usd

app.config["SESSION_PERMANENT"] = False
app.config["SESSION_TYPE"] = "filesystem"
Session(app)

db = Database(Path(__file__).with_name("finance.db"))



@app.after_request
def after_request(response):
    response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
    response.headers["Expires"] = 0
    response.headers["Pragma"] = "no-cache"
    return response


@app.route("/")
@login_required
def index():
    user_id = session["user_id"]

    rows = db.execute("""
        SELECT symbol, SUM(shares) AS shares
        FROM transactions
        WHERE user_id = ?
        GROUP BY symbol
        HAVING shares > 0
    """, user_id)

    cash = db.execute("SELECT cash FROM users WHERE id = ?", user_id)[0]["cash"]

    total = cash
    portfolio = []
    valuation_incomplete = False

    for row in rows:
        quote = lookup(row["symbol"])
        if quote is None:
            valuation_incomplete = True
            portfolio.append({"symbol": row["symbol"], "shares": row["shares"], "price": "Unavailable", "total": "Unavailable"})
            continue
        price = quote["price"]
        total_stock = price * row["shares"]
        portfolio.append({
            "symbol": row["symbol"],
            "shares": row["shares"],
            "price": usd(price),
            "total": usd(total_stock)
        })
        total += total_stock

    return render_template("index.html", portfolio=portfolio, cash=usd(cash), total=usd(total), valuation_incomplete=valuation_incomplete)


@app.route("/buy", methods=["GET", "POST"])
@login_required
def buy():
    if request.method == "POST":
        symbol = request.form.get("symbol", "").strip().upper()
        shares = request.form.get("shares")

        if not symbol:
            return apology("missing symbol", 400)
        if not shares or not shares.isdigit():
            return apology("invalid shares", 400)

        shares = int(shares)
        if shares <= 0:
            return apology("invalid shares", 400)

        quote = lookup(symbol)
        if quote is None:
            return apology("invalid symbol", 400)

        price = quote["price"]
        cost = price * shares

        user_id = session["user_id"]
        try:
            with db.transaction() as connection:
                update = connection.execute(
                    "UPDATE users SET cash = cash - ? WHERE id = ? AND cash >= ?",
                    (cost, user_id, cost),
                )
                if update.rowcount != 1:
                    raise InsufficientCash
                connection.execute("""
                    INSERT INTO transactions (user_id, symbol, shares, price)
                    VALUES (?, ?, ?, ?)
                """, (user_id, symbol, shares, price))
        except InsufficientCash:
            return apology("not enough cash", 400)

        flash("Bought!")
        return redirect("/")

    return render_template("buy.html")


@app.route("/history")
@login_required
def history():
    user_id = session["user_id"]

    rows = db.execute("""
        SELECT symbol, shares, price, timestamp
        FROM transactions
        WHERE user_id = ?
        ORDER BY timestamp DESC
    """, user_id)

    for row in rows:
        row["price"] = usd(row["price"])

    return render_template("history.html", rows=rows)


@app.route("/history.csv")
@login_required
def export_history():
    rows = db.execute("""
        SELECT symbol, shares, price, timestamp FROM transactions
        WHERE user_id = ? ORDER BY timestamp DESC
    """, session["user_id"])
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(["Symbol", "Shares", "Price", "Timestamp"])
    for row in rows:
        values = [row["symbol"], row["shares"], row["price"], row["timestamp"]]
        safe_values = [f"'{value}" if isinstance(value, str) and value.startswith(("=", "+", "-", "@", "\t", "\r")) else value for value in values]
        writer.writerow(safe_values)
    return Response(output.getvalue(), mimetype="text/csv", headers={
        "Content-Disposition": "attachment; filename=transaction-history.csv"
    })


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form.get("username", "").strip().lower()
        password = request.form.get("password", "")

        if not username:
            return apology("must provide username", 403)
        if not password:
            return apology("must provide password", 403)

        rows = db.execute("SELECT * FROM users WHERE username = ?", username)

        if len(rows) != 1 or not check_password_hash(rows[0]["hash"], password):
            return apology("invalid username and/or password", 403)

        session.clear()
        session["user_id"] = rows[0]["id"]

        return redirect("/")

    return render_template("login.html")


@app.route("/logout", methods=["POST"])
def logout():
    session.clear()
    return redirect("/")


@app.route("/quote", methods=["GET", "POST"])
@login_required
def quote():
    if request.method == "POST":
        symbol = request.form.get("symbol", "").strip().upper()

        if not symbol:
            return apology("missing symbol", 400)

        quote = lookup(symbol)
        if quote is None:
            return apology("invalid symbol", 400)

        return render_template("quoted.html", quote=quote)

    return render_template("quote.html")


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":

        username = request.form.get("username", "").strip().lower()
        password = request.form.get("password", "")
        confirmation = request.form.get("confirmation")

        if not username:
            return apology("must provide username", 400)
        if not password or len(password) < 8:
            return apology("password must be at least 8 characters", 400)
        if password != confirmation:
            return apology("passwords do not match", 400)

        rows = db.execute("SELECT * FROM users WHERE username = ?", username)
        if len(rows) > 0:
            return apology("username taken", 400)

        hash = generate_password_hash(password)

        new_id = db.execute("INSERT INTO users (username, hash) VALUES (?, ?)", username, hash)

        session.clear()
        session["user_id"] = new_id

        flash("Registered!")
        return redirect("/")

    return render_template("register.html")


@app.route("/sell", methods=["GET", "POST"])
@login_required
def sell():
    user_id = session["user_id"]

    symbols = db.execute("""
        SELECT symbol
        FROM transactions
        WHERE user_id = ?
        GROUP BY symbol
        HAVING SUM(shares) > 0
    """, user_id)

    if request.method == "POST":
        symbol = request.form.get("symbol", "").strip().upper()
        shares = request.form.get("shares")

        if not symbol:
            return apology("missing symbol", 400)
        if not shares or not shares.isdigit():
            return apology("invalid shares", 400)

        shares = int(shares)
        if shares <= 0:
            return apology("invalid shares", 400)

        quote = lookup(symbol)
        if quote is None:
            return apology("could not get stock price", 400)

        price = quote["price"]
        cash_add = price * shares
        try:
            with db.transaction() as connection:
                total = connection.execute("""
                    SELECT SUM(shares) AS total FROM transactions
                    WHERE user_id = ? AND symbol = ?
                """, (user_id, symbol)).fetchone()["total"]
                if total is None or shares > total:
                    raise InsufficientShares
                connection.execute("UPDATE users SET cash = cash + ? WHERE id = ?", (cash_add, user_id))
                connection.execute("""
                    INSERT INTO transactions (user_id, symbol, shares, price)
                    VALUES (?, ?, ?, ?)
                """, (user_id, symbol, -shares, price))
        except InsufficientShares:
            return apology("too many shares", 400)

        flash("Sold!")
        return redirect("/")

    return render_template("sell.html", symbols=symbols)


@app.route("/add_cash", methods=["GET", "POST"])
@login_required
def add_cash():
    if request.method == "POST":
        amount = request.form.get("amount")

        try:
            amount = round(float(amount), 2)
            if not math.isfinite(amount) or amount <= 0:
                return apology("invalid amount", 400)
        except (TypeError, ValueError):
            return apology("invalid amount", 400)

        db.execute("UPDATE users SET cash = cash + ? WHERE id = ?", amount, session["user_id"])

        flash("Cash added!")
        return redirect("/")

    return render_template("add_cash.html")


def errorhandler(e):
    """Handle error"""
    if isinstance(e, HTTPException):
        return apology(e.name, e.code)
    else:
        return apology("internal error", 500)


# Listen for errors
for code in default_exceptions:
    app.register_error_handler(code, errorhandler)
