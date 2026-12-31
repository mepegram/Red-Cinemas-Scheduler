# Red Cinemas Workforce Platform

Red Cinemas is a full-stack employee scheduling and workforce management application.

## Technology and current functionality

- Frontend: React, TypeScript, Vite, and Tailwind CSS
- Backend: Python 3.11+, FastAPI, and SQLAlchemy
- Local database: SQLite (`backend/red_cinemas.db`)
- Production database: PostgreSQL, including Neon
- Authentication: JWT bearer tokens and Argon2 password hashing
- Schema migrations: Alembic

The current app includes manager-created employee profiles and positions, weekly draft/published schedules, shift assignment and copy-to-next-week, availability, open shifts, shift trades, time-off requests, holidays and operating hours, team chat, manager announcements, and phone-friendly employee week/month calendars. The gross-pay estimate is local to the employee's browser.

Team chat and announcements are visible to all signed-in team members. Everyone can post in chat; only managers can post announcements. The messages page refreshes while open, but does not send notifications. Managers must confirm an availability override before saving or copying a conflicting shift.

Reusable shift templates, multiple employees assigned to a single shift, staffing-demand rules and generation, break planning, notifications, audit logs, exports, and labor-cost/coverage dashboards are **not implemented yet**. They remain on the prioritized roadmap in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md); this repository does not claim those features are production-ready.

## Local development

### Backend

Run these commands from the repository root in PowerShell:

```powershell
Set-Location .\backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"
Copy-Item .env.example .env
python -m uvicorn app.main:app --reload
```

For local development, the API creates missing SQLite tables and seeds demo positions, opening hours, holidays, and a demo manager. The demo manager is **local-development-only**: username `manager`, password `Manager123!`. Do not deploy or reuse that password.

The API runs at `http://127.0.0.1:8000`; interactive docs are at `http://127.0.0.1:8000/docs`.

### Frontend

In a second terminal:

```powershell
Set-Location .\frontend
npm install
npm run dev
```

The frontend runs at `http://127.0.0.1:5173`. Leave `VITE_API_URL` empty for local development; Vite proxies `/api` to the backend.

### Tests and production build

```powershell
Set-Location .\backend
python -m pytest

Set-Location ..\frontend
npm run build
```

The test configuration uses isolated in-memory SQLite databases and does not initialize or seed the developer's `backend/red_cinemas.db`.

## Environment variables

Keep real values in local `.env` files or Vercel project settings, never in source control. The example files contain placeholders only.

| Variable | Purpose |
| --- | --- |
| `APP_ENV` | `development` locally; `production` on Vercel. Vercel also defaults the app to production. |
| `DATABASE_URL` | Application connection. SQLite locally; use Neon's **pooled** PostgreSQL URL in production. |
| `DATABASE_URL_UNPOOLED` | Neon's direct PostgreSQL URL for Alembic migrations and one-time data copy. |
| `JWT_SECRET` | Signing secret; production requires a unique value of at least 32 characters. |
| `JWT_ALGORITHM` | JWT signing algorithm; defaults to `HS256`. |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | JWT lifetime. |
| `INVITATION_EXPIRE_HOURS` | Employee invitation lifetime. |
| `CORS_ORIGINS` | Comma-separated exact browser origins. Production requires HTTPS origins; do not use `*`. |
| `ENABLE_DEMO_SEED` | Local demo data only. Must be `false` in production. |
| `VITE_API_URL` | Frontend build-time API origin. Set this to the deployed backend URL in Vercel. |
| `SQLITE_SOURCE_URL` | SQLite source for the one-time data-copy script; defaults to `sqlite:///./red_cinemas.db`. |

Generate a JWT secret locally with `python -c "import secrets; print(secrets.token_urlsafe(48))"` and copy it directly into the backend's secret environment setting. Do not commit it.

## Neon PostgreSQL and Alembic

1. Create a Neon project. Copy the **pooled** connection string for `DATABASE_URL` and the **direct/unpooled** string for `DATABASE_URL_UNPOOLED`. Keep both private.
2. Configure the backend environment variables listed above. For production use `APP_ENV=production`, `ENABLE_DEMO_SEED=false`, a unique `JWT_SECRET`, and `CORS_ORIGINS` set to the deployed frontend's exact HTTPS origin.
3. From `backend`, run Alembic against the target database:

   ```powershell
   python -m alembic upgrade head
   ```

   Alembic uses `DATABASE_URL_UNPOOLED` when present. Run migrations as a deliberate deployment step, not during serverless requests.

### Copying existing SQLite data

The one-time copy script preserves the SQLite source and requires the PostgreSQL target to have the migrated schema. By default, it refuses to copy into a target that already contains application rows. To deliberately replace target application data, pass `--replace-target`; the script requires both `--execute` and the typed confirmation `REPLACE`. The delete and copy run in one transaction, so a failed copy leaves the target rows unchanged. The schema and Alembic version table are not replaced.

1. Stop the local app and make a backup of `backend\red_cinemas.db`.
2. Set `DATABASE_URL` to the Neon pooled URL and `DATABASE_URL_UNPOOLED` to the Neon direct URL in `backend\.env`. Keep `SQLITE_SOURCE_URL` at its default or set it to the backed-up database path.
3. Run `python -m alembic upgrade head` from `backend` to create the empty Neon schema.
4. Preview source and target row counts with `python -m scripts.copy_sqlite_to_postgres --replace-target`. Confirm they are the intended databases before proceeding.
5. To replace existing target rows, run `python -m scripts.copy_sqlite_to_postgres --replace-target --execute` and type `REPLACE` when prompted. For an empty target, use `python -m scripts.copy_sqlite_to_postgres --execute`.
6. If copying the current local demo database, rotate the imported manager password immediately with `python -m app.bootstrap_manager --reset-existing`. For a new, empty database, run `python -m app.bootstrap_manager` to create the first manager and default positions/hours.

The local SQLite file remains unchanged. Replacement removes all existing application rows in the PostgreSQL target, so check the preview carefully and take a backup before proceeding.

### Manager profiles and account setup

An existing manager account without an employee profile can open **My shifts** and link itself to one active, unlinked employee profile with the **Manager** position. The link is saved to that account and cannot be changed from the page.

For a new manager, create their employee profile with the **Manager** position, then choose **Invite manager** in Employees. Their single-use invitation creates a manager account already linked to that profile. The backend checks the profile's Manager position again when the invitation is used. Run `python -m alembic upgrade head` before deploying this change.

### Employee name corrections and shift checklists

Managers can use **Edit name** on an employee card to correct a first or last name. The correction updates the employee profile, so schedules display the corrected name without changing the employee's account or shifts.

Employees with an assigned **Concessions** or **Ushers** position can open **Shift checklist**, choose their role and opening/closing shift, and mark tasks as they go. Progress is saved per employee and date. Managers can open **Checklists**, filter by date, position, and shift, and see each employee’s progress and latest completion timestamp. The source tasks are maintained in `backend/app/checklists.py`; repeat-round items become due again after their displayed interval.

Managers can add or remove **time-off blackout dates** under **Hours & holidays**. Employees can see upcoming dates there and cannot submit a time-off request whose date range includes one. Adding a blackout does not change requests that were already submitted.

Run `python -m alembic upgrade head` before deploying these features to add the checklist-progress and blackout-date tables.

## Separate Vercel projects from this repository

Create **two Vercel projects** connected to `mepegram/Red-Cinemas-Scheduler`. Set each project's **Root Directory** separately:

### Frontend project

- Root Directory: `frontend`
- Framework preset: Vite
- Build command: `npm run build`
- Output directory: `dist`
- Environment variable: `VITE_API_URL=https://<your-backend-project>.vercel.app`

The frontend build reads `VITE_API_URL`; redeploy the frontend after changing it.

### Backend project

- Root Directory: `backend`
- Vercel detects FastAPI from `pyproject.toml`; its `tool.vercel.entrypoint` is `app.main:app`.
- Add `APP_ENV=production`, `DATABASE_URL` (Neon pooled), `DATABASE_URL_UNPOOLED` (Neon direct), `JWT_SECRET`, `CORS_ORIGINS`, and `ENABLE_DEMO_SEED=false` in the Vercel project's environment settings.
- Set `CORS_ORIGINS` to the frontend's exact deployed origin, such as `https://<your-frontend-project>.vercel.app`. Add any custom domain origins explicitly; wildcard origins are rejected.

Deploy the backend, apply migrations and bootstrap/import data, then deploy the frontend. Verify the API at `https://<your-backend-project>.vercel.app/api/health`, then sign in through the frontend.

Vercel's project root and FastAPI entrypoint behavior are described in the [Vercel FastAPI deployment docs](https://vercel.com/docs/frameworks/backend/fastapi). Neon pooled and direct connection guidance is in the [Neon SQLAlchemy guide](https://neon.com/docs/guides/sqlalchemy).

## Excel

Excel is suitable for schedule exports and reports, but not as the live database. PostgreSQL remains the source of truth so concurrent updates, relationships, permissions, and transactions can be handled reliably. Excel export is a planned reporting feature, not currently implemented.
