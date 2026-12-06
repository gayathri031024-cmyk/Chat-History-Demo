import os

os.environ["DATABASE_URL"] = "sqlite:///:memory:"

import pytest
from fastapi.testclient import TestClient

import app as app_module
from app import Base, app, engine

client = TestClient(app)


@pytest.fixture(autouse=True)
def fresh_db():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)


def signup(email="a@example.com"):
    r = client.post("/auth/register", json={"email": email, "password": "password123"})
    assert r.status_code == 201
    return {"Authorization": f"Bearer {r.json()['token']}"}


def test_empty_history_for_new_user():
    h = signup()
    assert client.get("/conversations", headers=h).json() == []


def test_requires_login():
    assert client.get("/conversations").status_code == 401
    assert client.get("/conversations", headers={"Authorization": "Bearer junk"}).status_code == 401


def test_create_list_and_read_back():
    h = signup()
    conv = client.post("/conversations", json={"content": "How do I focus?"}, headers=h).json()
    items = client.get("/conversations", headers=h).json()
    assert [i["id"] for i in items] == [conv["id"]]
    msgs = client.get(f"/conversations/{conv['id']}/messages", headers=h).json()
    assert [m["role"] for m in msgs] == ["user", "assistant"]


def test_history_survives_new_login():
    signup()
    h1 = {"Authorization": "Bearer " + client.post(
        "/auth/login", json={"email": "a@example.com", "password": "password123"}).json()["token"]}
    client.post("/conversations", json={"content": "Hello"}, headers=h1)
    h2 = {"Authorization": "Bearer " + client.post(
        "/auth/login", json={"email": "a@example.com", "password": "password123"}).json()["token"]}
    assert len(client.get("/conversations", headers=h2).json()) == 1


def test_user_cannot_see_or_change_another_users_chat():
    a = signup("a@example.com")
    b = signup("b@example.com")
    conv = client.post("/conversations", json={"content": "private"}, headers=a).json()
    assert client.get("/conversations", headers=b).json() == []
    assert client.get(f"/conversations/{conv['id']}/messages", headers=b).status_code == 404
    assert client.post(f"/conversations/{conv['id']}/messages", json={"content": "x"}, headers=b).status_code == 404
    assert client.delete(f"/conversations/{conv['id']}", headers=b).status_code == 404
    assert len(client.get("/conversations", headers=a).json()) == 1


def test_follow_up_message_and_order():
    h = signup()
    conv = client.post("/conversations", json={"content": "first"}, headers=h).json()
    client.post(f"/conversations/{conv['id']}/messages", json={"content": "second"}, headers=h)
    msgs = client.get(f"/conversations/{conv['id']}/messages", headers=h).json()
    assert [m["content"] for m in msgs if m["role"] == "user"] == ["first", "second"]


def test_delete_removes_conversation_and_messages():
    h = signup()
    conv = client.post("/conversations", json={"content": "bye"}, headers=h).json()
    assert client.delete(f"/conversations/{conv['id']}", headers=h).status_code == 204
    assert client.get("/conversations", headers=h).json() == []


def test_validation_and_duplicate_signup():
    h = signup()
    assert client.post("/conversations", json={"content": ""}, headers=h).status_code == 422
    r = client.post("/auth/register", json={"email": "A@example.com", "password": "password123"})
    assert r.status_code == 409
    assert client.post("/auth/login", json={"email": "a@example.com", "password": "wrongpass1"}).status_code == 401


def test_most_recent_conversation_first():
    h = signup()
    first = client.post("/conversations", json={"content": "one"}, headers=h).json()
    second = client.post("/conversations", json={"content": "two"}, headers=h).json()
    client.post(f"/conversations/{first['id']}/messages", json={"content": "again"}, headers=h)
    ids = [c["id"] for c in client.get("/conversations", headers=h).json()]
    assert ids == [first["id"], second["id"]]


def test_database_url_handling():
    assert app_module.normalize_db_url("postgres://u:p@h/db") == "postgresql+psycopg2://u:p@h/db"
    assert app_module.normalize_db_url("postgresql://u:p@h/db") == "postgresql+psycopg2://u:p@h/db"
    assert app_module.normalize_db_url("sqlite:///./demo.db") == "sqlite:///./demo.db"
    # building the engine must not pass SQLite-only options to PostgreSQL
    eng = app_module.make_engine("postgresql://u:p@localhost/db")
    assert eng.dialect.name == "postgresql"


def test_reply_gets_conversation_context(monkeypatch):
    seen = []

    def fake(messages):
        seen.append(messages)
        return "ok"

    monkeypatch.setattr(app_module, "generate_reply", fake)
    h = signup()
    conv = client.post("/conversations", json={"content": "first"}, headers=h).json()
    client.post(f"/conversations/{conv['id']}/messages", json={"content": "second"}, headers=h)
    assert [m["content"] for m in seen[1]] == ["first", "ok", "second"]


def test_failed_reply_saves_nothing(monkeypatch):
    from fastapi import HTTPException

    def boom(messages):
        raise HTTPException(502, "The assistant is unavailable right now. Please try again.")

    monkeypatch.setattr(app_module, "generate_reply", boom)
    h = signup()
    r = client.post("/conversations", json={"content": "hi"}, headers=h)
    assert r.status_code == 502
    assert client.get("/conversations", headers=h).json() == []


def test_llm_helper_with_and_without_key(monkeypatch):
    import llm

    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    assert llm.generate_reply([{"role": "user", "content": "hi"}]).startswith("(demo reply)")

    class FakeResponse:
        def raise_for_status(self):
            pass

        def json(self):
            return {"choices": [{"message": {"content": " AI is software that learns. "}}]}

    monkeypatch.setenv("GROQ_API_KEY", "test-key")
    monkeypatch.setattr(llm.httpx, "post", lambda *a, **k: FakeResponse())
    assert llm.generate_reply([{"role": "user", "content": "what is ai"}]) == "AI is software that learns."

    def fail(*a, **k):
        raise llm.httpx.ConnectError("down")

    monkeypatch.setattr(llm.httpx, "post", fail)
    from fastapi import HTTPException
    with pytest.raises(HTTPException) as e:
        llm.generate_reply([{"role": "user", "content": "x"}])
    assert e.value.status_code == 502
