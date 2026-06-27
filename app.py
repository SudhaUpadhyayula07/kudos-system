"""
app.py — Kudos System Flask application.
"""

import os
import logging
from datetime import datetime, timezone
from functools import wraps

import bcrypt
from flask import (
    Flask,
    request,
    jsonify,
    session,
    send_from_directory,
    abort,
)

from database import get_db, init_db, seed_db

# ---------------------------------------------------------------------------
# App setup
# ---------------------------------------------------------------------------

app = Flask(__name__, static_folder="static", template_folder="templates")
app.secret_key = os.environ.get("SECRET_KEY", "dev-secret-change-in-production")

logging.basicConfig(
    filename="app.log",
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
)
audit_logger = logging.getLogger("audit")
audit_handler = logging.FileHandler("audit.log")
audit_logger.addHandler(audit_handler)
audit_logger.setLevel(logging.INFO)


# ---------------------------------------------------------------------------
# Auth helpers
# ---------------------------------------------------------------------------

def get_current_user():
    user_id = session.get("user_id")
    if not user_id:
        return None
    conn = get_db()
    user = conn.execute("SELECT * FROM users WHERE id = ? AND is_active = 1", (user_id,)).fetchone()
    conn.close()
    return user


def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if not get_current_user():
            return jsonify({"success": False, "data": None,
                            "error": {"code": "UNAUTHORIZED", "message": "Login required"}}), 401
        return f(*args, **kwargs)
    return decorated


def admin_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        user = get_current_user()
        if not user:
            return jsonify({"success": False, "data": None,
                            "error": {"code": "UNAUTHORIZED", "message": "Login required"}}), 401
        if not user["is_admin"]:
            return jsonify({"success": False, "data": None,
                            "error": {"code": "FORBIDDEN", "message": "Admin access required"}}), 403
        return f(*args, **kwargs)
    return decorated


def ok(data):
    return jsonify({"success": True, "data": data, "error": None})


def err(code, message, status=400):
    return jsonify({"success": False, "data": None,
                    "error": {"code": code, "message": message}}), status


# ---------------------------------------------------------------------------
# Serve frontend
# ---------------------------------------------------------------------------

@app.route("/")
@app.route("/admin/moderation")
def index():
    return send_from_directory("templates", "index.html")


# ---------------------------------------------------------------------------
# Auth endpoints
# ---------------------------------------------------------------------------

@app.route("/api/auth/login", methods=["POST"])
def login():
    body = request.get_json(silent=True) or {}
    username = (body.get("username") or "").strip()
    password = (body.get("password") or "")

    if not username or not password:
        return err("VALIDATION_ERROR", "Username and password are required")

    conn = get_db()
    user = conn.execute(
        "SELECT * FROM users WHERE username = ? AND is_active = 1", (username,)
    ).fetchone()
    conn.close()

    if not user or not bcrypt.checkpw(password.encode(), user["password_hash"].encode()):
        return err("AUTH_ERROR", "Invalid username or password", 401)

    session["user_id"] = user["id"]
    return ok({
        "id": user["id"],
        "username": user["username"],
        "email": user["email"],
        "is_admin": bool(user["is_admin"]),
    })


@app.route("/api/auth/logout", methods=["POST"])
def logout():
    session.clear()
    return ok({"message": "Logged out"})


@app.route("/api/auth/me")
def me():
    user = get_current_user()
    if not user:
        return err("UNAUTHORIZED", "Not logged in", 401)
    return ok({
        "id": user["id"],
        "username": user["username"],
        "email": user["email"],
        "is_admin": bool(user["is_admin"]),
    })


# ---------------------------------------------------------------------------
# Users endpoint
# ---------------------------------------------------------------------------

@app.route("/api/users")
@login_required
def list_users():
    current = get_current_user()
    conn = get_db()
    users = conn.execute(
        "SELECT id, username FROM users WHERE is_active = 1 AND id != ? ORDER BY username",
        (current["id"],),
    ).fetchall()
    conn.close()
    return ok([{"id": u["id"], "username": u["username"]} for u in users])


# ---------------------------------------------------------------------------
# Kudos endpoints
# ---------------------------------------------------------------------------

@app.route("/api/kudos", methods=["GET"])
@login_required
def get_kudos():
    try:
        page = max(1, int(request.args.get("page", 1)))
        per_page = min(50, max(1, int(request.args.get("per_page", 20))))
    except ValueError:
        return err("VALIDATION_ERROR", "page and per_page must be integers")

    offset = (page - 1) * per_page
    conn = get_db()

    total = conn.execute(
        "SELECT COUNT(*) FROM kudos WHERE is_visible = 1"
    ).fetchone()[0]

    rows = conn.execute("""
        SELECT k.id, k.message, k.created_at,
               s.username AS sender, r.username AS recipient
        FROM kudos k
        JOIN users s ON k.sender_id = s.id
        JOIN users r ON k.recipient_id = r.id
        WHERE k.is_visible = 1
        ORDER BY k.created_at DESC
        LIMIT ? OFFSET ?
    """, (per_page, offset)).fetchall()
    conn.close()

    return ok({
        "kudos": [
            {
                "id": r["id"],
                "sender": r["sender"],
                "recipient": r["recipient"],
                "message": r["message"],
                "created_at": r["created_at"],
            }
            for r in rows
        ],
        "page": page,
        "per_page": per_page,
        "total": total,
        "has_more": offset + per_page < total,
    })


@app.route("/api/kudos", methods=["POST"])
@login_required
def create_kudos():
    current = get_current_user()
    body = request.get_json(silent=True) or {}

    recipient_id = body.get("recipient_id")
    message = (body.get("message") or "").strip()

    # Validation
    if not recipient_id:
        return err("VALIDATION_ERROR", "Please select a recipient")
    if not message:
        return err("VALIDATION_ERROR", "Message cannot be empty")
    if len(message) > 500:
        return err("VALIDATION_ERROR", "Message must be 500 characters or fewer")

    conn = get_db()

    # Self-kudos guard
    if int(recipient_id) == current["id"]:
        conn.close()
        return err("VALIDATION_ERROR", "You cannot give kudos to yourself")

    # Recipient must exist and be active
    recipient = conn.execute(
        "SELECT id FROM users WHERE id = ? AND is_active = 1", (recipient_id,)
    ).fetchone()
    if not recipient:
        conn.close()
        return err("VALIDATION_ERROR", "Recipient not found")

    # Duplicate detection (same sender + recipient + message within 60s)
    duplicate = conn.execute("""
        SELECT id FROM kudos
        WHERE sender_id = ? AND recipient_id = ? AND message = ?
          AND created_at > datetime('now', '-60 seconds')
    """, (current["id"], recipient_id, message)).fetchone()
    if duplicate:
        conn.close()
        return err("DUPLICATE_ERROR", "You already sent this kudos recently. Please wait a moment.")

    conn.execute(
        "INSERT INTO kudos (sender_id, recipient_id, message) VALUES (?, ?, ?)",
        (current["id"], recipient_id, message),
    )
    conn.commit()
    new_id = conn.execute("SELECT last_insert_rowid()").fetchone()[0]

    row = conn.execute("""
        SELECT k.id, k.message, k.created_at,
               s.username AS sender, r.username AS recipient
        FROM kudos k
        JOIN users s ON k.sender_id = s.id
        JOIN users r ON k.recipient_id = r.id
        WHERE k.id = ?
    """, (new_id,)).fetchone()
    conn.close()

    return ok({
        "id": row["id"],
        "sender": row["sender"],
        "recipient": row["recipient"],
        "message": row["message"],
        "created_at": row["created_at"],
    }), 201


# ---------------------------------------------------------------------------
# Admin moderation endpoints
# ---------------------------------------------------------------------------

@app.route("/api/admin/kudos", methods=["GET"])
@admin_required
def admin_list_kudos():
    conn = get_db()
    rows = conn.execute("""
        SELECT k.id, k.message, k.created_at, k.is_visible,
               k.moderated_at, k.moderation_reason,
               s.username AS sender, r.username AS recipient,
               m.username AS moderated_by_name
        FROM kudos k
        JOIN users s ON k.sender_id = s.id
        JOIN users r ON k.recipient_id = r.id
        LEFT JOIN users m ON k.moderated_by = m.id
        ORDER BY k.created_at DESC
    """).fetchall()
    conn.close()

    return ok([
        {
            "id": r["id"],
            "sender": r["sender"],
            "recipient": r["recipient"],
            "message": r["message"],
            "created_at": r["created_at"],
            "is_visible": bool(r["is_visible"]),
            "moderated_by": r["moderated_by_name"],
            "moderated_at": r["moderated_at"],
            "moderation_reason": r["moderation_reason"],
        }
        for r in rows
    ])


@app.route("/api/admin/kudos/<int:kudos_id>", methods=["PATCH"])
@admin_required
def admin_update_kudos(kudos_id):
    current = get_current_user()
    body = request.get_json(silent=True) or {}

    if "is_visible" not in body:
        return err("VALIDATION_ERROR", "is_visible field is required")

    is_visible = bool(body["is_visible"])
    reason = (body.get("reason") or "").strip() or None

    conn = get_db()
    existing = conn.execute("SELECT id FROM kudos WHERE id = ?", (kudos_id,)).fetchone()
    if not existing:
        conn.close()
        return err("NOT_FOUND", "Kudos not found", 404)

    conn.execute("""
        UPDATE kudos
        SET is_visible = ?, moderated_by = ?, moderated_at = CURRENT_TIMESTAMP,
            moderation_reason = ?
        WHERE id = ?
    """, (is_visible, current["id"], reason, kudos_id))
    conn.commit()
    conn.close()

    action = "unhide" if is_visible else "hide"
    audit_logger.info(f"admin={current['username']} action={action} kudos_id={kudos_id} reason={reason}")

    return ok({"id": kudos_id, "is_visible": is_visible})


@app.route("/api/admin/kudos/<int:kudos_id>", methods=["DELETE"])
@admin_required
def admin_delete_kudos(kudos_id):
    current = get_current_user()
    conn = get_db()
    existing = conn.execute("SELECT id FROM kudos WHERE id = ?", (kudos_id,)).fetchone()
    if not existing:
        conn.close()
        return err("NOT_FOUND", "Kudos not found", 404)

    conn.execute("DELETE FROM kudos WHERE id = ?", (kudos_id,))
    conn.commit()
    conn.close()

    audit_logger.info(f"admin={current['username']} action=delete kudos_id={kudos_id}")
    return ok({"deleted": True, "id": kudos_id})


# ---------------------------------------------------------------------------
# Error handlers
# ---------------------------------------------------------------------------

@app.errorhandler(404)
def not_found(e):
    return err("NOT_FOUND", "Resource not found", 404)


@app.errorhandler(500)
def server_error(e):
    logging.exception("Unhandled error")
    return err("SERVER_ERROR", "An unexpected error occurred", 500)


# ---------------------------------------------------------------------------
# Startup
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    init_db()
    seed_db()
    app.run(debug=True, port=5000)
