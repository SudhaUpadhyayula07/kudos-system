# Kudos System

An internal employee recognition portal built with Flask + vanilla JS. Staff give kudos to colleagues; a live feed displays all recent kudos on the dashboard. Admins can hide or delete inappropriate content.

---

## Quick Start

```bash
# 1. Install dependencies
pip install -r requirements.txt

# 2. Run (auto-creates DB and seeds demo users)
python app.py
```

Open **http://localhost:5000**

---

## Demo Accounts

| Username | Password     | Role  |
|----------|-------------|-------|
| alice    | password123 | User  |
| bob      | password123 | User  |
| carol    | password123 | User  |
| admin    | admin123    | Admin |

---

## Features

- **Give kudos** — searchable colleague picker, 500-char message, live counter
- **Public feed** — newest first, paginated, auto-updates on submission
- **Self-kudos blocked** — both UI and server-side
- **Duplicate detection** — same message to same person within 60s is rejected
- **Content moderation** — admin panel at `/admin/moderation` to hide/unhide/delete
- **Audit log** — all moderation actions written to `audit.log`

---

## Project Structure

```
kudos-system/
├── app.py              # Flask application & all API endpoints
├── database.py         # SQLite schema, connection helper, seed data
├── requirements.txt
├── SPECIFICATION.md    # Full spec used to drive development
├── templates/
│   └── index.html      # Single-page frontend
├── static/
│   ├── css/style.css
│   └── js/app.js
└── tests/
    └── test_api.py     # 23 pytest tests
```

---

## Running Tests

```bash
pytest tests/ -v
```

---

## API Reference

| Method | Path | Auth | Description |
|--------|------|------|-------------|
| POST | `/api/auth/login` | — | Login |
| POST | `/api/auth/logout` | User | Logout |
| GET | `/api/auth/me` | User | Current user |
| GET | `/api/users` | User | Colleague list (excludes self) |
| GET | `/api/kudos` | User | Paginated feed (`?page=1&per_page=20`) |
| POST | `/api/kudos` | User | Submit kudos |
| GET | `/api/admin/kudos` | Admin | All kudos incl. hidden |
| PATCH | `/api/admin/kudos/:id` | Admin | Hide/unhide |
| DELETE | `/api/admin/kudos/:id` | Admin | Permanent delete |
