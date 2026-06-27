# Kudos System Specification

**Project:** Internal Employee Kudos Portal  
**Author:** Graduate Developer, Datacom  
**Status:** APPROVED  
**Version:** 1.1 (refined to include content moderation)

---

## Overview

A lightweight recognition feature for the internal employee portal that lets staff publicly appreciate each other. Users give kudos to colleagues; all submissions appear in a live feed on the dashboard. Administrators can moderate content to keep the space positive and professional.

---

## Functional Requirements

### User Stories

1. **As a logged-in user**, I can select a colleague from a dropdown list so that I know my kudos will reach the right person.
2. **As a logged-in user**, I can write a short message of appreciation (max 500 characters) and submit it as a kudos.
3. **As a logged-in user**, I can view a public feed of recently submitted kudos on the main dashboard, ordered by newest first.
4. **As a logged-in user**, I cannot give kudos to myself, as self-kudos undermines the intent of the feature.
5. **As an administrator**, I can hide or permanently delete any kudos message that is inappropriate, spam, or duplicated, so the feed remains a safe and meaningful space.
6. **As an administrator**, I can view all kudos including hidden ones (flagged clearly) in a moderation panel.
7. **As any user**, I receive clear error feedback if my submission fails validation or network errors occur.

### Acceptance Criteria

#### Story 1 — Colleague Selection
- Dropdown lists all active users except the currently logged-in user
- Dropdown is searchable (type-ahead filter) for organisations with many employees
- Selecting a user populates the recipient field; reloading clears the form

#### Story 2 — Kudos Submission
- Message field enforces a 500-character maximum with a live character counter
- Empty message or no recipient selected: form shows inline validation errors, submission blocked
- On successful submission: form clears, success toast shown, feed updates immediately
- Duplicate detection: same sender + same recipient + identical message within 60 seconds is rejected with a user-friendly error

#### Story 3 — Public Feed
- Feed shows the 20 most recent visible kudos on initial load
- Infinite scroll or "Load more" button fetches older kudos in pages of 20
- Each card shows: sender name, recipient name, message, relative timestamp (e.g. "3 minutes ago")
- Only kudos where `is_visible = true` appear in the public feed

#### Story 4 — No Self-Kudos
- The currently logged-in user is excluded from the recipient dropdown
- Backend also rejects self-kudos (server-side guard, not relying solely on UI)

#### Story 5 & 6 — Content Moderation
- Admin-only route `/admin/moderation` lists all kudos including hidden ones
- Each row shows: sender, recipient, message, timestamp, `is_visible` status, and action buttons
- **Hide**: sets `is_visible = false`; kudos disappears from public feed immediately
- **Unhide**: restores `is_visible = true`; kudos reappears in public feed
- **Delete**: permanently removes the record after a confirmation dialog
- Moderation actions are logged: `moderated_by`, `moderated_at`, `reason` stored on the record
- Non-admin users receive a 403 if they attempt to access moderation endpoints

#### Story 7 — Error Handling
- Network failure: toast with "Something went wrong. Please try again."
- Validation failure: inline field-level messages
- Session expiry: redirect to login page

---

## Technical Design

### Stack

| Layer | Technology |
|---|---|
| Frontend | Vanilla HTML/CSS/JavaScript (single-page, no build step required) |
| Backend | Python 3.11 + Flask |
| Database | SQLite (file-based, zero-config for internal tool) |
| Auth | Session-based (Flask-Login) |

### Database Schema

#### Table: `users`

| Column | Type | Constraints |
|---|---|---|
| `id` | INTEGER | PRIMARY KEY AUTOINCREMENT |
| `username` | TEXT | NOT NULL, UNIQUE |
| `email` | TEXT | NOT NULL, UNIQUE |
| `password_hash` | TEXT | NOT NULL |
| `is_admin` | BOOLEAN | NOT NULL, DEFAULT false |
| `is_active` | BOOLEAN | NOT NULL, DEFAULT true |
| `created_at` | DATETIME | NOT NULL, DEFAULT CURRENT_TIMESTAMP |

#### Table: `kudos`

| Column | Type | Constraints | Notes |
|---|---|---|---|
| `id` | INTEGER | PRIMARY KEY AUTOINCREMENT | |
| `sender_id` | INTEGER | NOT NULL, FK → users.id | |
| `recipient_id` | INTEGER | NOT NULL, FK → users.id | sender_id ≠ recipient_id enforced by CHECK |
| `message` | TEXT | NOT NULL | max 500 chars enforced at app level |
| `created_at` | DATETIME | NOT NULL, DEFAULT CURRENT_TIMESTAMP | |
| `is_visible` | BOOLEAN | NOT NULL, DEFAULT true | **Added for moderation** |
| `moderated_by` | INTEGER | FK → users.id, NULLABLE | Admin who last actioned this record |
| `moderated_at` | DATETIME | NULLABLE | Timestamp of last moderation action |
| `moderation_reason` | TEXT | NULLABLE | Optional free-text reason from admin |

**Indexes:**
- `idx_kudos_created_at` on `(created_at DESC)` — feed query performance
- `idx_kudos_recipient` on `(recipient_id)` — future "kudos I received" view
- `idx_kudos_visible` on `(is_visible, created_at DESC)` — public feed filter

### API Endpoints

#### Authentication

| Method | Path | Description |
|---|---|---|
| POST | `/api/auth/login` | Accepts `{username, password}`, returns session cookie |
| POST | `/api/auth/logout` | Clears session |
| GET | `/api/auth/me` | Returns current user profile |

#### Users

| Method | Path | Auth | Description |
|---|---|---|---|
| GET | `/api/users` | Required | Returns list of all active users (id, username) for dropdown |

#### Kudos

| Method | Path | Auth | Description |
|---|---|---|---|
| GET | `/api/kudos` | Required | Returns paginated visible kudos feed. Query params: `page` (default 1), `per_page` (default 20, max 50) |
| POST | `/api/kudos` | Required | Creates a new kudos. Body: `{recipient_id, message}` |

#### Moderation (Admin only)

| Method | Path | Auth | Description |
|---|---|---|---|
| GET | `/api/admin/kudos` | Admin | All kudos including hidden, with moderation metadata |
| PATCH | `/api/admin/kudos/:id` | Admin | Update `is_visible`. Body: `{is_visible, reason}` |
| DELETE | `/api/admin/kudos/:id` | Admin | Permanently delete a kudos |

**Standard response envelope:**
```json
{
  "success": true,
  "data": { ... },
  "error": null
}
```

**Error response:**
```json
{
  "success": false,
  "data": null,
  "error": { "code": "VALIDATION_ERROR", "message": "Message cannot be empty" }
}
```

### Frontend Components

```
App
├── LoginPage          — username/password form
├── Dashboard          — main view for logged-in users
│   ├── KudosForm      — colleague picker + message textarea + submit
│   └── KudosFeed      — paginated list of KudosCard components
│       └── KudosCard  — avatar initials, names, message, timestamp
└── AdminPanel         — /admin/moderation (admin only)
    └── ModerationTable — all kudos with Hide/Unhide/Delete actions
```

**State management:** minimal — DOM manipulation + fetch API. No framework dependency.

### Security Considerations

- Passwords hashed with `bcrypt` (work factor 12)
- All API endpoints validate session; unauthenticated requests return 401
- Admin endpoints additionally check `user.is_admin`; non-admins receive 403
- Message content HTML-escaped on render (prevent XSS)
- CSRF protection via `Flask-WTF` secret-key signed tokens on state-changing requests
- SQLite queries use parameterised statements throughout (prevent SQL injection)
- Rate limiting: max 10 kudos submissions per user per minute (prevent spam)
- Self-kudos blocked at both API and database (CHECK constraint) layers

### Performance Considerations

- Feed query uses the `idx_kudos_visible` composite index; expected sub-10ms for <100k rows
- Pagination keeps payloads small (20 records default)
- User list for dropdown cached in memory for 60 seconds (small internal team, rarely changes)
- SQLite sufficient for internal tool (<500 concurrent users); can migrate to PostgreSQL without API changes

### Error Handling & Logging

- Flask error handlers for 400, 401, 403, 404, 500 return JSON in standard envelope
- All unhandled exceptions logged to `app.log` with stack trace
- Moderation actions written to dedicated `audit.log`: `{timestamp, admin_id, action, kudos_id}`
- Frontend shows user-friendly toasts; raw error codes never exposed to UI

---

## Implementation Plan

### Phase 1 — Foundation
1. Project scaffold: directory structure, `requirements.txt`, `app.py` entry point
2. Database module: schema creation, migration helper
3. Seed script: create demo users (2 regular, 1 admin) with hashed passwords

### Phase 2 — Backend API
4. Auth endpoints: login, logout, me
5. Users endpoint: active user list
6. Kudos endpoints: feed (GET) + submission (POST) with validation + duplicate check
7. Admin moderation endpoints: list all, patch visibility, delete

### Phase 3 — Frontend
8. Login page: form + fetch to `/api/auth/login`
9. Dashboard layout: split into form panel and feed panel
10. KudosForm: searchable dropdown, textarea with counter, submit handler
11. KudosFeed: fetch on load, render cards, "Load more" pagination
12. AdminPanel: moderation table with action buttons + confirmation modal

### Phase 4 — Quality & Deployment
13. Input validation (client + server) and error display
14. Responsive CSS (mobile-first, works on 320px+)
15. Manual smoke test of all user stories
16. `README.md` with setup and run instructions

### Dependencies Between Tasks
- Tasks 4–7 depend on Task 2 (database)
- Tasks 8–12 depend on Tasks 4–7 (API must exist)
- Task 13 cuts across phases 2 and 3
- Task 16 depends on all prior tasks

### Testing Strategy
- Backend: `pytest` unit tests for validation logic, duplicate detection, auth guards
- API: `pytest` + Flask test client for all endpoints (happy path + error cases)
- Frontend: manual testing in Chrome + Firefox; keyboard navigation verified

### Deployment
- Run locally: `python app.py` (Flask dev server, port 5000)
- Production: swap to `gunicorn app:app` behind nginx
- Environment variables: `SECRET_KEY`, `DATABASE_PATH` (defaults provided for dev)
- `Dockerfile` included for containerised deployment
