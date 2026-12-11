import jwt
import pytest
from fastapi.testclient import TestClient

from app.config import settings
from app.main import app
from app.security import create_token

client = TestClient(app)


def login(email="owner@brightfuture.demo", password=None):
    return client.post("/api/login", json={"email": email, "password": password or settings.demo_password})


def auth(email="owner@brightfuture.demo"):
    return {"Authorization": f"Bearer {login(email).json()['access_token']}"}


@pytest.mark.parametrize("email,institute", [("owner@brightfuture.demo", "Bright Future Academy"),
                                            ("owner@successpoint.demo", "Success Point Classes")])
def test_both_demo_accounts(email, institute):
    assert client.get("/api/me", headers=auth(email)).json()["institute"] == institute


@pytest.mark.parametrize("email,password", [("owner@brightfuture.demo", "wrong"),
                                            ("nobody@x.demo", "wrong"), ("' OR 1=1 --", "x")])
def test_bad_login(email, password):
    assert login(email, password).status_code == 401


@pytest.mark.parametrize("token", [
    "garbage",
    jwt.encode({"sub": "1", "institute_id": 1, "exp": 9999999999}, "x" * 40, algorithm="HS256"),
    create_token(1, 1, minutes=-5),
    create_token(1, 2),  # user 1 does not belong to institute 2
])
def test_bad_tokens(token):
    assert client.get("/api/dashboard", headers={"Authorization": f"Bearer {token}"}).status_code == 401


def test_login_required():
    assert client.get("/api/dashboard").status_code == 401
    assert client.post("/api/chat", json={"question": "hi"}).status_code == 401


def test_client_cannot_choose_institute():
    response = client.post("/api/chat", headers=auth(),
                           json={"question": "How many students?", "institute_id": 2})
    assert response.status_code == 422


def test_dashboards_differ_per_institute():
    a = client.get("/api/dashboard", headers=auth()).json()
    b = client.get("/api/dashboard", headers=auth("owner@successpoint.demo")).json()
    assert a["students"] == b["students"] == 50
    assert a["top_pending"] != b["top_pending"]


def test_clarification_follow_up():
    first = client.post("/api/chat", headers=auth(), json={"question": "Show payment history"}).json()
    assert first["status"] == "clarify"
    second = client.post("/api/chat", headers=auth(),
                         json={"question": "R007", "context": "Show payment history"}).json()
    assert second["status"] == "ok" and second["intent"] == "payment_history"


def test_row_limit(monkeypatch):
    monkeypatch.setattr(settings, "max_rows", 3)
    body = client.post("/api/chat", headers=auth(), json={"question": "How much fee is pending?"}).json()
    assert len(body["rows"]) == 3 and "Showing the first 3" in body["answer"]


def test_long_question_rejected():
    assert client.post("/api/chat", headers=auth(), json={"question": "a" * 501}).status_code == 422


def test_unsupported_filter_is_not_silently_ignored():
    body = client.post("/api/chat", headers=auth(),
                       json={"question": "How much did the JEE batch collect?"}).json()
    assert body["status"] == "unanswerable" and body["rows"] == []
