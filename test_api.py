"""
tests/test_api.py — Pytest tests for the Kudos System API.

Run from project root:
    pytest tests/ -v
"""

import os
import sys
import tempfile
import pytest

# Point the app at a temp DB
_tmp_db = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
os.environ["DATABASE_PATH"] = _tmp_db.name

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

import database
import app as flask_app


@pytest.fixture(scope="module")
def client():
    database.init_db()
    database.seed_db()
    flask_app.app.config["TESTING"] = True
    flask_app.app.config["SECRET_KEY"] = "test-secret"
    with flask_app.app.test_client() as c:
        yield c


def login_as(client, username, password="password123"):
    return client.post(
        "/api/auth/login",
        json={"username": username, "password": password},
        content_type="application/json",
    )


# ─── Auth tests ───────────────────────────────────────────────────────────

def test_login_success(client):
    r = login_as(client, "alice")
    assert r.status_code == 200
    data = r.get_json()
    assert data["success"] is True
    assert data["data"]["username"] == "alice"
    assert data["data"]["is_admin"] is False


def test_login_wrong_password(client):
    r = login_as(client, "alice", "wrongpassword")
    assert r.status_code == 401
    assert r.get_json()["success"] is False


def test_login_unknown_user(client):
    r = login_as(client, "nobody")
    assert r.status_code == 401


def test_me_unauthenticated(client):
    with flask_app.app.test_client() as fresh:
        r = fresh.get("/api/auth/me")
        assert r.status_code == 401


def test_logout(client):
    login_as(client, "alice")
    r = client.post("/api/auth/logout")
    assert r.status_code == 200
    assert r.get_json()["data"]["message"] == "Logged out"


# ─── Users tests ──────────────────────────────────────────────────────────

def test_list_users_requires_auth(client):
    with flask_app.app.test_client() as fresh:
        r = fresh.get("/api/users")
        assert r.status_code == 401


def test_list_users_excludes_self(client):
    login_as(client, "alice")
    r = client.get("/api/users")
    assert r.status_code == 200
    usernames = [u["username"] for u in r.get_json()["data"]]
    assert "alice" not in usernames
    assert "bob" in usernames


# ─── Kudos creation tests ─────────────────────────────────────────────────

def _get_user_id(client, username):
    r = client.get("/api/users")
    users = r.get_json()["data"]
    for u in users:
        if u["username"] == username:
            return u["id"]
    return None


def test_create_kudos_success(client):
    login_as(client, "alice")
    bob_id = _get_user_id(client, "bob")
    r = client.post("/api/kudos", json={"recipient_id": bob_id, "message": "Great work!"})
    assert r.status_code == 201
    data = r.get_json()["data"]
    assert data["sender"] == "alice"
    assert data["recipient"] == "bob"
    assert data["message"] == "Great work!"


def test_create_kudos_self_kudos_rejected(client):
    login_as(client, "alice")
    r = client.get("/api/auth/me")
    alice_id = r.get_json()["data"]["id"]
    r = client.post("/api/kudos", json={"recipient_id": alice_id, "message": "I am great!"})
    assert r.status_code == 400
    assert r.get_json()["error"]["code"] == "VALIDATION_ERROR"


def test_create_kudos_empty_message(client):
    login_as(client, "alice")
    bob_id = _get_user_id(client, "bob")
    r = client.post("/api/kudos", json={"recipient_id": bob_id, "message": ""})
    assert r.status_code == 400


def test_create_kudos_message_too_long(client):
    login_as(client, "alice")
    bob_id = _get_user_id(client, "bob")
    r = client.post("/api/kudos", json={"recipient_id": bob_id, "message": "x" * 501})
    assert r.status_code == 400


def test_create_kudos_no_recipient(client):
    login_as(client, "alice")
    r = client.post("/api/kudos", json={"message": "Hello!"})
    assert r.status_code == 400


def test_create_kudos_unknown_recipient(client):
    login_as(client, "alice")
    r = client.post("/api/kudos", json={"recipient_id": 9999, "message": "Hello!"})
    assert r.status_code == 400


# ─── Feed tests ───────────────────────────────────────────────────────────

def test_feed_returns_kudos(client):
    login_as(client, "alice")
    r = client.get("/api/kudos")
    assert r.status_code == 200
    body = r.get_json()
    assert body["success"] is True
    assert "kudos" in body["data"]
    assert isinstance(body["data"]["kudos"], list)


def test_feed_pagination_params(client):
    login_as(client, "alice")
    r = client.get("/api/kudos?page=1&per_page=5")
    assert r.status_code == 200
    data = r.get_json()["data"]
    assert data["per_page"] == 5
    assert data["page"] == 1


def test_feed_invalid_page_param(client):
    login_as(client, "alice")
    r = client.get("/api/kudos?page=abc")
    assert r.status_code == 400


# ─── Moderation tests ─────────────────────────────────────────────────────

def test_admin_list_requires_admin(client):
    login_as(client, "alice")
    r = client.get("/api/admin/kudos")
    assert r.status_code == 403


def test_admin_list_as_admin(client):
    login_as(client, "admin", "admin123")
    r = client.get("/api/admin/kudos")
    assert r.status_code == 200
    kudos = r.get_json()["data"]
    assert isinstance(kudos, list)
    assert len(kudos) > 0


def test_admin_hide_kudos(client):
    # Create a kudos to hide
    login_as(client, "alice")
    bob_id = _get_user_id(client, "bob")
    create_r = client.post("/api/kudos", json={"recipient_id": bob_id, "message": "To be hidden"})
    kudos_id = create_r.get_json()["data"]["id"]

    # Now hide it as admin
    login_as(client, "admin", "admin123")
    r = client.patch(f"/api/admin/kudos/{kudos_id}",
                     json={"is_visible": False, "reason": "Test hide"})
    assert r.status_code == 200
    assert r.get_json()["data"]["is_visible"] is False


def test_admin_unhide_kudos(client):
    login_as(client, "admin", "admin123")
    # Get first hidden kudos
    all_kudos = client.get("/api/admin/kudos").get_json()["data"]
    hidden = next((k for k in all_kudos if not k["is_visible"]), None)
    assert hidden is not None, "Need a hidden kudos for this test"

    r = client.patch(f"/api/admin/kudos/{hidden['id']}",
                     json={"is_visible": True, "reason": "Restoring"})
    assert r.status_code == 200
    assert r.get_json()["data"]["is_visible"] is True


def test_admin_delete_kudos(client):
    # Create a kudos then delete it
    login_as(client, "alice")
    bob_id = _get_user_id(client, "bob")
    create_r = client.post("/api/kudos", json={"recipient_id": bob_id, "message": "Delete me"})
    kudos_id = create_r.get_json()["data"]["id"]

    login_as(client, "admin", "admin123")
    r = client.delete(f"/api/admin/kudos/{kudos_id}")
    assert r.status_code == 200
    assert r.get_json()["data"]["deleted"] is True

    # Verify gone from admin list
    all_kudos = client.get("/api/admin/kudos").get_json()["data"]
    assert not any(k["id"] == kudos_id for k in all_kudos)


def test_admin_delete_nonexistent(client):
    login_as(client, "admin", "admin123")
    r = client.delete("/api/admin/kudos/999999")
    assert r.status_code == 404


def test_hidden_kudos_not_in_public_feed(client):
    # Create and hide a kudos
    login_as(client, "carol")
    bob_id = _get_user_id(client, "bob")
    create_r = client.post("/api/kudos", json={"recipient_id": bob_id, "message": "Hidden from feed"})
    kudos_id = create_r.get_json()["data"]["id"]

    login_as(client, "admin", "admin123")
    client.patch(f"/api/admin/kudos/{kudos_id}", json={"is_visible": False})

    # Public feed should not show it
    login_as(client, "alice")
    feed = client.get("/api/kudos").get_json()["data"]["kudos"]
    assert not any(k["id"] == kudos_id for k in feed)
