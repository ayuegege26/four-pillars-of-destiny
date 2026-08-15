# Guanxiang — Four Pillars of Destiny Research Platform

Guanxiang is a research and learning platform for traditional calendars, Four Pillars of Destiny, and related folk-culture materials. The calculation engine produces a structured chart first; optional AI interpretation receives the chart and the user's question as a separate step. Reference retrieval remains an independent, auditable feature.

The Chinese project overview is in [README.md](README.md). The bilingual account-management specification is in [docs/ACCOUNT_ADMINISTRATION.md](docs/ACCOUNT_ADMINISTRATION.md).

## Features

- Gregorian and lunar-calendar input, leap-month handling, timezone validation, and optional approximate true-solar-time correction.
- Deterministic Four Pillars output with solar-term boundaries, element counts, auxiliary fields, void branches, and Da Yun periods.
- Unknown birth-time mode: keeps the stable first three pillars and exposes 12 time candidates instead of inventing a time.
- Account history with browser-scoped guest history and account-scoped history.
- Optional usernames: users can edit their username after registration and log in with either username or email.
- A Remember this device option backed by persistent HttpOnly sessions.
- Two account roles: `admin` and `user`.
- Independent account AI permission: an administrator may disable AI analysis while leaving chart calculation available.
- Administrator console for account listing, role/status/AI permission changes, password reset, account deletion, and AI-analysis audit records. Only the hard-coded primary administrator `ayuegege26@gmail.com` can change account roles.
- Suspended-account notification page with the suspension reason and administrator contact.
- Encrypted storage for user-supplied OpenAI-compatible API keys.

This project is for traditional-culture research, study, and entertainment. It is not medical, legal, financial, relationship, career, or other real-world decision advice.

## Stack

- Backend: FastAPI, SQLite, `lunar-python`
- Frontend: React, TypeScript, Vite
- Deployment: Docker Compose or a standalone Uvicorn process
- Optional AI: DeepSeek or another OpenAI-compatible endpoint

## Quick start on Windows

Run these commands from the repository root in PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r api\requirements.txt

# Create a local environment file and fill in values outside Git.
Copy-Item .env.example .env

# Build the SQLite database and import the bundled source snapshots.
.\.venv\Scripts\python.exe scripts\seed_db.py

# Build the frontend.
npm.cmd --prefix web install
npm.cmd --prefix web run build

# Serve the built site and API together.
.\.venv\Scripts\python.exe -m uvicorn api.app:app --host 127.0.0.1 --port 8000
```

Open <http://127.0.0.1:8000>. The API documentation is at <http://127.0.0.1:8000/docs>.

For development with Vite, run the API separately and then:

```powershell
npm.cmd --prefix web run dev
```

The optional classic-text ingestion and semantic-indexing steps are documented in [docs/REFERENCE_RETRIEVAL.md](docs/REFERENCE_RETRIEVAL.md).

## Administrator bootstrap

Set `GUANXIANG_ADMIN_EMAIL` to the exact email that should own the administrator role before the first registration or application startup:

```powershell
$env:GUANXIANG_ADMIN_EMAIL = 'admin@example.com'
```

The hard-coded primary administrator `ayuegege26@gmail.com` is always promoted to `admin` during database initialization. `GUANXIANG_ADMIN_EMAIL` can still promote an additional bootstrap administrator, but only the primary administrator can change roles. Keep `GUANXIANG_ADMIN_EMAIL` and all passwords outside the repository.

User-supplied AI provider keys are encrypted at rest. Set a stable, private `GUANXIANG_API_CONFIG_KEY` in the runtime environment before enabling per-account provider settings. Never commit `.env`, runtime databases, API keys, cookies, or browser profiles.

## Account administration

After an administrator logs in, open **Administrator Console / 管理员后台** from the account page or the top navigation.

The console can:

- list every account's email, role, status, timestamps, chart count, and AI-analysis count;
- switch an account between `admin` and `user` when the signed-in administrator is the primary administrator; other administrators do not see a role control;
- switch another account between `active` and `suspended`; administrators cannot suspend themselves, and the primary administrator is always active;
- enable or disable that account's AI analysis independently of chart calculation;
- set a new password for another non-primary account, invalidating its existing sessions; other administrators cannot reset the primary administrator's password;
- delete an account and its chart history, AI-analysis records, provider configuration, and sessions; the primary administrator cannot be deleted;
- inspect and delete individual AI-analysis audit records.

Suspension requires one of these reason codes: improper use, owner request, another necessary reason, or a manually written reason. A suspended login receives `403` with `detail.code = account_suspended`; the frontend routes the user to a dedicated notification page and displays only the entered text for a manually written reason, plus `ayuegege26@gmail.com`.

The API contract and safety rules are documented in [docs/ACCOUNT_ADMINISTRATION.md](docs/ACCOUNT_ADMINISTRATION.md).

## Verification

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe scripts\verify_project.py
npm.cmd --prefix web run build
```

The repository's operational guidance covers backups, Docker health checks, rollback, and NAS deployment in [docs/OPERATIONS.md](docs/OPERATIONS.md).

## API endpoints

The most relevant account and administration endpoints are:

| Method | Endpoint | Purpose |
| --- | --- | --- |
| `POST` | `/api/auth/register` | Register and create a session |
| `POST` | `/api/auth/login` | Log in, or return suspension details |
| `GET` | `/api/auth/me` | Read the current account state |
| `PATCH` | `/api/account/profile` | Edit or clear the current username |
| `GET` | `/api/admin/users` | List all accounts; administrator only |
| `PATCH` | `/api/admin/users/{id}` | Change role, status, AI permission, or suspension reason |
| `POST` | `/api/admin/users/{id}/reset-password` | Set another account's password |
| `DELETE` | `/api/admin/users/{id}` | Delete an account and its owned data |
| `GET` | `/api/admin/ai-analyses` | List all account AI-analysis records |
| `DELETE` | `/api/admin/ai-analyses/{id}` | Delete one AI-analysis record |

## Deployment notes

Use a local checkout or a separate deployment workspace for changes. Preserve the runtime database and secret environment file outside the image. Before replacing a production container:

1. back up the SQLite database;
2. build and health-check a candidate image on a separate port;
3. verify schema migration and the admin API with a temporary test account;
4. replace the service and probe the real public listener;
5. keep the previous image/container available for rollback.

See [docs/DEPLOYMENT_STATUS.md](docs/DEPLOYMENT_STATUS.md) and [docs/OPERATIONS.md](docs/OPERATIONS.md) for the existing deployment workflow.
