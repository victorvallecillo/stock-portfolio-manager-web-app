import importlib.util
import pathlib
import sqlite3
import sys

import pytest

APP_DIR = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP_DIR))
spec = importlib.util.spec_from_file_location("portfolio_app", APP_DIR / "app.py")
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


@pytest.fixture()
def client(tmp_path, monkeypatch):
    database_path = tmp_path / "finance-test.db"
    connection = sqlite3.connect(database_path)
    connection.executescript((APP_DIR / "schema.sql").read_text())
    connection.commit()
    connection.close()
    monkeypatch.setattr(module, "db", module.Database(database_path))
    module.app.config.update(TESTING=True, SECRET_KEY="test-secret")
    with module.app.test_client() as client:
        yield client


def csrf(client, path="/login"):
    response = client.get(path)
    assert response.status_code == 200
    with client.session_transaction() as session:
        return session["csrf_token"]


def signed_in(client):
    token = csrf(client, "/register")
    response = client.post("/register", data={"csrf_token": token, "username": "victor", "password": "correct-horse-123", "confirmation": "correct-horse-123"})
    assert response.status_code == 302


def test_helpers_render_errors_and_return_sample_quotes():
    with module.app.test_request_context("/"):
        assert module.apology("A useful message", 400)[1] == 400
    quote = module.lookup(" aapl ")
    assert quote == {"name": "Apple Inc.", "price": 100.00, "symbol": "AAPL", "source": "demo"}
    assert module.lookup("bad symbol") is None
    assert module.lookup("UNKNOWN") is None


def test_post_requests_require_csrf(client):
    assert client.post("/login", data={"username": "someone", "password": "anything"}).status_code == 400


def test_register_login_logout_and_password_policy(client):
    token = csrf(client, "/register")
    short = client.post("/register", data={"csrf_token": token, "username": "victor", "password": "short", "confirmation": "short"})
    assert short.status_code == 400
    token = csrf(client, "/register")
    created = client.post("/register", data={"csrf_token": token, "username": "victor", "password": "correct-horse-123", "confirmation": "correct-horse-123"})
    assert created.status_code == 302
    token = csrf(client, "/")
    assert client.post("/logout", data={"csrf_token": token}).status_code == 302
    token = csrf(client, "/login")
    response = client.post("/login", data={"csrf_token": token, "username": "victor", "password": "correct-horse-123"})
    assert response.status_code == 302


def test_csv_export_is_private_and_formula_safe(client):
    signed_in(client)
    assert client.get("/history.csv").status_code == 200
    with client.session_transaction() as session:
        user_id = session["user_id"]
    module.db.execute("INSERT INTO transactions (user_id, symbol, shares, price) VALUES (?, ?, ?, ?)", user_id, "=1+1", 1, 20)
    response = client.get("/history.csv")
    assert response.mimetype == "text/csv"
    assert b"'=1+1" in response.data
    client.post("/logout", data={"csrf_token": csrf(client, "/")})
    assert client.get("/history.csv").status_code == 302


def test_buy_sell_update_cash_and_reject_unowned_shares(client):
    signed_in(client)
    token = csrf(client, "/buy")
    response = client.post("/buy", data={"csrf_token": token, "symbol": "aapl", "shares": "2"})
    assert response.status_code == 302
    with client.session_transaction() as session:
        user_id = session["user_id"]
    assert module.db.execute("SELECT cash FROM users WHERE id = ?", user_id)[0]["cash"] == 9800
    token = csrf(client, "/sell")
    response = client.post("/sell", data={"csrf_token": token, "symbol": "AAPL", "shares": "1"})
    assert response.status_code == 302
    assert module.db.execute("SELECT cash FROM users WHERE id = ?", user_id)[0]["cash"] == 9900
    token = csrf(client, "/sell")
    response = client.post("/sell", data={"csrf_token": token, "symbol": "MSFT", "shares": "1"})
    assert response.status_code == 400


def test_sample_quote_is_clear_about_demo_data(client):
    signed_in(client)
    assert "fixed examples, not live market data" in client.get("/").get_data(as_text=True)
    token = csrf(client, "/quote")
    response = client.post("/quote", data={"csrf_token": token, "symbol": "NVDA"})
    assert response.status_code == 200
    assert "Fictional practice value" in response.get_data(as_text=True)
