Link to Walkthrough Video Preview: https://drive.google.com/file/d/1lE4Z5NGTlcAJEyiSOJOTTLK4XVWsrFmr/view?usp=sharing
# CollabDocs Backend API

CollabDocs is an API-only collaborative document platform built with Django REST Framework. It supports users, workspaces, role-based collaborators, documents, document versions, comments/replies, tags, invitations, audit logs, request logging middleware, transactions, filtering, query optimisation, and aggregation endpoints.

## What is included

- Django 5 + DRF backend
- PostgreSQL through Docker Compose
- JWT authentication with SimpleJWT
- 8 UUID-based domain models: `Workspace`, `WorkspaceMember`, `Invitation`, `Document`, `DocumentVersion`, `Comment`, `Tag`, `AuditLog`
- `WorkspaceMember` unique constraint on `(workspace, user)`
- `Workspace.is_active` defaulting to `True`
- `TextChoices` enums for roles, document statuses, invitation statuses, and audit actions
- Many-to-many relation between documents and tags
- Self-referential threaded comments
- `transaction.atomic()` for workspace creation, member add, invite creation, document versioning, comments, and audit-log writes
- `Document` post-save signal that writes `AuditLog` entries for creates and updates
- Custom request logging middleware printing method, path, status code, and response time in milliseconds
- Query optimisation with `select_related`, `prefetch_related`, `values_list`, `Q` objects, `annotate`, and `aggregate`/`Count`
- Postman collection at repository root: `CollabDocs.postman_collection.json`

## Requirements

Install these before running:

- Python 3.10+
- Docker Desktop
- Postman
- Git

## Setup

Clone or open the project folder, then create a virtual environment.

### Windows PowerShell

```bash
python -m venv venv
venv\Scripts\activate
```

### macOS/Linux

```bash
python3 -m venv venv
source venv/bin/activate
```

Install dependencies:

```bash
pip install -r requirements.txt
```

Create your local environment file:

```bash
cp .env.example .env
```

On Windows PowerShell, use:

```powershell
copy .env.example .env
```

## Start PostgreSQL

Make sure Docker Desktop is running, then run:

```bash
docker compose up -d
```

Check the container:

```bash
docker ps
```

If port `5432` is already in use, change `DB_PORT` in `.env` and the port mapping in `docker-compose.yml`, for example `5433:5432`.

## Apply migrations

```bash
python manage.py migrate
```

All migrations are committed and should apply cleanly from scratch.

## Seed demo data

```bash
python manage.py seed_demo
```

This creates demo users:

| Username | Password | Role in demo workspace |
|---|---|---|
| admin | admin12345 | admin |
| editor | editor12345 | editor |
| viewer | viewer12345 | viewer |

## Run server

```bash
python manage.py runserver
```

Base URL:

```txt
http://127.0.0.1:8000/api/
```

Health check:

```txt
GET http://127.0.0.1:8000/api/health/
```

## Postman

Import this collection from the repository root:

```txt
CollabDocs.postman_collection.json
```

The collection is organised into folders:

- Users
- Workspaces
- Documents
- Comments
- Tags
- Audit Logs

Run the requests in order. The collection stores tokens and IDs automatically in collection variables.

## Main endpoints

### Auth and users

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/api/auth/register/` | Register user |
| POST | `/api/auth/login/` | Login and get JWT |
| GET | `/api/users/me/` | Current user |
| GET | `/api/users/` | List/search users |

### Workspaces

| Method | Endpoint | Purpose |
|---|---|---|
| GET/POST | `/api/workspaces/` | List/create workspaces |
| GET/PUT/PATCH/DELETE | `/api/workspaces/{id}/` | Retrieve/update/delete workspace |
| GET | `/api/workspaces/{id}/members/` | List members |
| POST | `/api/workspaces/{id}/add-member/` | Add member; duplicate returns `409 Conflict` |
| POST | `/api/workspaces/{id}/invite/` | Invite collaborator |
| GET | `/api/workspaces/{id}/stats/` | Aggregated workspace stats |

### Documents

| Method | Endpoint | Purpose |
|---|---|---|
| GET/POST | `/api/documents/` | List/create documents |
| GET/PUT/PATCH/DELETE | `/api/documents/{id}/` | Retrieve/update/delete document |
| GET | `/api/documents/{id}/versions/` | Version history |
| POST | `/api/documents/{id}/add-tag/` | Attach tag |
| GET | `/api/documents/summary/` | Aggregated document summary |

### Comments

| Method | Endpoint | Purpose |
|---|---|---|
| GET/POST | `/api/comments/` | List/create comments |
| GET/PUT/PATCH/DELETE | `/api/comments/{id}/` | Retrieve/update/delete comment |
| GET | `/api/comments/{id}/replies/` | Threaded replies |
| POST | `/api/comments/{id}/resolve/` | Mark resolved |

### Tags and audit logs

| Method | Endpoint | Purpose |
|---|---|---|
| GET/POST | `/api/tags/` | List/create tags |
| GET | `/api/tags/stats/` | Aggregated tag usage |
| GET | `/api/audit-logs/` | List audit logs |
| GET | `/api/audit-logs/summary/` | Aggregated audit summary |

## Filtering examples

The API supports filters using `icontains`, `in`, `gte`, and `lte` patterns.

```txt
GET /api/documents/?q=django&status=draft,published&tag=api
GET /api/workspaces/?q=engineering&is_active=true
GET /api/comments/?document=<document_id>&is_resolved=false
GET /api/audit-logs/?action=created,updated&model_name=Document
```

## Atomic rollback demo for video

To prove rollback, create a document with an invalid `tag_ids` value:

```json
{
  "workspace": "<workspace_id>",
  "title": "Rollback Proof Doc",
  "content": "This document should not persist because the tag is invalid.",
  "status": "draft",
  "tag_ids": ["11111111-1111-1111-1111-111111111111"]
}
```

Expected result:

- API returns `400 Bad Request`
- No document is saved
- No document version is saved
- No document audit log is committed

This happens because document creation, tag assignment validation, version creation, and audit logging are inside a single `transaction.atomic()` flow.

## Middleware demo for video

During Postman requests, watch the Django terminal. You should see logs like:

```txt
[CollabDocs] POST /api/documents/ -> 201 (42.18 ms)
[CollabDocs] GET /api/workspaces/<id>/stats/ -> 200 (12.44 ms)
```

## AuditLog signal demo for video

1. Create a document.
2. Update the document title or content.
3. Call:

```txt
GET /api/audit-logs/?model_name=Document
```

You should see `created` and `updated` logs written by the `Document` post-save signal.

## Run tests

```bash
python manage.py test
```

## Demo video checklist

Your 5–10 minute video should show:

1. Docker PostgreSQL running.
2. `python manage.py migrate` applying migrations.
3. `python manage.py seed_demo` seeding data.
4. Login through Postman.
5. Workspace creation where owner becomes admin automatically.
6. Duplicate member add returning `409 Conflict`.
7. Document creation creating version 1.
8. Document update creating a new version and audit log.
9. Invalid tag document creation proving rollback.
10. Middleware logs in the Django terminal.
11. Aggregation endpoint, for example `/api/workspaces/{id}/stats/` or `/api/documents/summary/`.

Paste your Loom/Google Drive demo video link here before submission:

```txt
DEMO_VIDEO_LINK=PASTE_YOUR_LINK_HERE
```

## GitHub submission

Do not commit your real `.env`. Commit `.env.example` only.

```bash
git init
git add .
git commit -m "Initial CollabDocs backend submission"
git branch -M main
git remote add origin YOUR_GITHUB_REPO_URL
git push -u origin main
```

Submit:

- GitHub repository link
- Demo video link
