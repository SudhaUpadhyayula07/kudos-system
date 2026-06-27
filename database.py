"""
database.py — SQLite schema creation, connection helper, and seed data.
"""

import sqlite3
import os
import bcrypt
from datetime import datetime

DATABASE_PATH = os.environ.get("DATABASE_PATH", "kudos.db")


def get_db():
    """Return a new database connection with row_factory set."""
    conn = sqlite3.connect(DATABASE_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    """Create tables and indexes if they do not exist."""
    conn = get_db()
    cursor = conn.cursor()

    cursor.executescript("""
        CREATE TABLE IF NOT EXISTS users (
            id          INTEGER  PRIMARY KEY AUTOINCREMENT,
            username    TEXT     NOT NULL UNIQUE,
            email       TEXT     NOT NULL UNIQUE,
            password_hash TEXT   NOT NULL,
            is_admin    BOOLEAN  NOT NULL DEFAULT 0,
            is_active   BOOLEAN  NOT NULL DEFAULT 1,
            created_at  DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS kudos (
            id                  INTEGER  PRIMARY KEY AUTOINCREMENT,
            sender_id           INTEGER  NOT NULL REFERENCES users(id),
            recipient_id        INTEGER  NOT NULL REFERENCES users(id),
            message             TEXT     NOT NULL,
            created_at          DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
            is_visible          BOOLEAN  NOT NULL DEFAULT 1,
            moderated_by        INTEGER  REFERENCES users(id),
            moderated_at        DATETIME,
            moderation_reason   TEXT,
            CHECK (sender_id != recipient_id)
        );

        CREATE INDEX IF NOT EXISTS idx_kudos_created_at
            ON kudos (created_at DESC);

        CREATE INDEX IF NOT EXISTS idx_kudos_recipient
            ON kudos (recipient_id);

        CREATE INDEX IF NOT EXISTS idx_kudos_visible
            ON kudos (is_visible, created_at DESC);
    """)

    conn.commit()
    conn.close()


def seed_db():
    """Insert demo users if the users table is empty."""
    conn = get_db()
    existing = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
    if existing > 0:
        conn.close()
        return

    demo_users = [
        ("alice", "alice@datacom.com", "password123", 0),
        ("bob",   "bob@datacom.com",   "password123", 0),
        ("carol", "carol@datacom.com", "password123", 0),
        ("admin", "admin@datacom.com", "admin123",    1),
    ]

    for username, email, password, is_admin in demo_users:
        pw_hash = bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()
        conn.execute(
            "INSERT INTO users (username, email, password_hash, is_admin) VALUES (?,?,?,?)",
            (username, email, pw_hash, is_admin),
        )

    conn.commit()
    conn.close()
    print("Seeded demo users: alice, bob, carol (password: password123) | admin (password: admin123)")
