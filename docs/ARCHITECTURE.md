# Red Cinemas Architecture

## Folder structure

```text
backend/
  app/
    core/
    routers/
    bootstrap_manager.py
    db.py
    models.py
    schemas.py
  alembic.ini
  migrations/
    env.py
    versions/
  tests/
frontend/
  src/
    App.tsx
    Scheduling.tsx
    lib/
```

SQLAlchemy models are shared by local SQLite and production PostgreSQL. `DATABASE_URL` selects the application database; PostgreSQL URLs are normalized to the psycopg 3 driver.

## Persistence and deployment

- Local development defaults to `backend/red_cinemas.db` and keeps its existing auto-create/seed behavior.
- Production requires PostgreSQL, a unique JWT secret, exact HTTPS CORS origins, and disabled demo seeding. Vercel deployments do not create tables or seed demo accounts in the application lifespan.
- Alembic migrations run explicitly with `DATABASE_URL_UNPOOLED` when set, so Neon schema changes use the direct connection rather than a pooled application connection.
- The regular-hours data migration updates recurring hours but preserves date-specific overrides. It must be run explicitly for existing databases; its downgrade cannot recover overwritten custom hours.
- The initial migration creates the current model schema. Its downgrade intentionally refuses to drop tables; database teardown requires a separate, reviewed plan.
- `scripts/copy_sqlite_to_postgres.py` validates the model schema, requires an empty migrated target, copies rows in dependency order within a transaction, advances PostgreSQL sequences, and leaves the SQLite source untouched.
- The FastAPI Vercel project uses `backend` as its root and `app.main:app` as its entrypoint. The Vite project uses `frontend` as its root and points `VITE_API_URL` at the backend deployment.

## Initial database models

| Model | Key relationships |
| --- | --- |
| User | One-to-one with EmployeeProfile; role is MANAGER or EMPLOYEE |
| EmployeeProfile | Belongs to an optional User; has positions and invitations |
| Position | Many-to-many with EmployeeProfile |
| EmployeeInvitation | Single-use manager-generated code linked to an employee profile and requested account role |
| Schedule | One draft or published schedule per Sunday-starting week |
| Shift | Assigned or open employee/position slot with local start/end times; Manager-position shifts must be assigned |
| OperatingHours | Recurring opening and closing times for each weekday |
| OperatingHoursOverride | Date-specific hours or closure for holidays and special weeks |
| Holiday | Named date, including generated general holidays and manager-added dates |
| AvailabilityRule | Employee's recurring weekly available windows; no times means open availability |
| AvailabilityChange | Applied availability changes after initial setup, used for the monthly approval threshold |
| AvailabilityRequest | The employee's latest availability change awaiting manager review |
| TimeOffRequest | Employee date-range request reviewed by a manager |
| ShiftTradeRequest | Employee shift offer or swap accepted by a coworker and reviewed by a manager |
| OpenShiftRequest | Employee request for a posted Concessions or Ushers shift, reviewed by a manager |

The current `Shift` model supports one assigned employee or an open slot. Notifications, audit events, shift templates, multi-employee shifts, staffing requirements, and actual-time records have not yet been implemented.

## Initial REST API

| Method | Endpoint | Purpose |
| --- | --- | --- |
| POST | `/api/auth/login` | Authenticate an account and return a JWT |
| POST | `/api/auth/register` | Register an employee through a valid invitation |
| GET | `/api/auth/me` | Return the authenticated user's profile |
| POST | `/api/auth/me/manager-profile` | Link an unlinked manager account to an active Manager employee profile |
| POST | `/api/employees` | Manager creates an employee profile |
| GET | `/api/employees` | Manager lists employee profiles |
| GET | `/api/employees/{id}` | Authorized role retrieves an employee profile |
| POST | `/api/employees/{id}/invitations` | Manager creates a single-use employee or Manager invitation |
| GET | `/api/schedules?week_start=YYYY-MM-DD` | Manager loads or creates a weekly draft |
| GET | `/api/schedules/range?start_date=YYYY-MM-DD&end_date=YYYY-MM-DD` | Manager reads schedules for a month view |
| POST/PUT/DELETE | `/api/schedules/{id}/shifts` | Manager adds, edits, or removes draft shifts |
| POST | `/api/schedules/{id}/copy-next-week` | Manager copies a week's shifts into the next week only when that destination is empty |
| POST | `/api/schedules/{id}/publish` | Manager publishes the weekly schedule |
| POST | `/api/schedules/{id}/unpublish` | Manager returns a published week to draft |
| POST | `/api/schedules/{id}/publish?category=manager` or `staff` | Publish manager-position or staff-position shifts independently |
| POST | `/api/schedules/{id}/unpublish?category=manager` or `staff` | Return only that part of the schedule to draft |
| GET/PUT | `/api/me/availability` | Employee or linked manager reads or updates recurring availability |
| GET/PATCH | `/api/availability-requests` and `/api/availability-requests/{employee_id}` | Manager reviews the latest pending availability request |
| GET | `/api/me/schedule?week_start=YYYY-MM-DD` | Employee or linked manager sees published personal shifts and overlapping coworkers |
| GET | `/api/calendar?start_date=YYYY-MM-DD&end_date=YYYY-MM-DD` | Authenticated users see operating hours and named holidays |
| GET/PUT | `/api/operating-hours` | Manager reads or updates recurring weekly hours |
| GET/PUT | `/api/operating-hours/week?week_start=YYYY-MM-DD` | Manager reads or updates date-specific hours for a week |
| GET/POST/DELETE | `/api/holidays` and `/api/holidays/{id}` | Manager lists, adds, or removes custom holidays |
| POST | `/api/blackout-dates/batch` | Manager atomically adds multiple blackout dates |
| GET | `/api/me/open-shifts` | Employee sees future open shifts matching their positions |
| GET | `/api/me/open-shift-requests` | Employee sees the status of their open-shift requests |
| POST | `/api/open-shifts/{id}/requests` | Employee requests an open shift |
| GET/PATCH | `/api/open-shift-requests` and `/api/open-shift-requests/{id}` | Manager reviews open-shift requests |
| GET/POST | `/api/me/shift-trades` | Employee or linked manager views coworker offers and posts a shift offer or swap request |
| GET | `/api/me/shift-trades/available-shifts` | Employee lists future shifts eligible to offer or swap |
| GET | `/api/me/shift-trades/{id}/swap-options` | Employee lists their compatible shifts for an offered swap |
| PATCH | `/api/me/shift-trades/{id}/response` | Coworker accepts or declines a shift request |
| PATCH | `/api/me/shift-trades/{id}/cancel` | Requester cancels an open shift request |
| GET/PATCH | `/api/shift-trades` and `/api/shift-trades/{id}` | Manager reviews accepted shift offers and swaps |

Availability change counting begins when the approval migration is applied; earlier changes are not reconstructed. Initial setup and unchanged saves do not count. After three applied changes in an Eastern Time calendar month, further changes await manager approval and the existing rules remain active. Employees can replace or cancel a pending request, and reviews reject stale versions.
| GET/POST | `/api/time-off` | Employee views requests or submits a request |
| PATCH | `/api/time-off/{id}` | Manager approves or denies a time-off request |

## Implementation roadmap

1. **Persistence and deployment:** PostgreSQL/Neon connections, Alembic, safe SQLite-to-PostgreSQL transfer, and separate Vercel frontend/API projects.
2. **Security baseline:** production-safe manager bootstrap and password rotation, rate limiting, tighter session controls, and auditable manager actions.
3. **Manager workflows:** profile/position editing, shift templates, multi-employee staffing, exports, and published-change handling.
4. **Theater staffing:** editable coverage rules, peak/volume modeling, availability and time-off-aware warnings, overtime/day-off suggestions, break/overnight handling, and reviewable schedule generation.
5. **Employee experience:** temporary availability, in-app schedule-change notifications, and complete employee account flows.
6. **Labor management:** department/hour coverage, staffing targets, scheduled-hours and manager-only wage estimates, and Excel/printer reports. Actual time worked remains separate from scheduled time.

## Security boundaries

Authorization is enforced only in FastAPI dependencies and route checks. The frontend hides controls, but every protected endpoint independently verifies the JWT role and resource ownership. Manager invitations are created only for active Manager profiles, and registration rechecks that role before creating the linked manager account. Existing manager accounts can link once to an unclaimed active Manager profile; linked managers' employee-facing endpoints remain scoped to that profile. Invitation codes are stored as hashes and expire after a configurable period. Passwords are hashed with Argon2. Sensitive information such as manager-entered pay rates and private time-off reasons is excluded from employee-facing responses. The employee gross-pay estimate uses a rate saved only in that browser and does not send it to the API.

Production settings now reject SQLite, weak/default JWT secrets, wildcard or non-HTTPS CORS origins, and demo seeding. The known demo manager is only created in development. Rate limiting, audit logs, and expanded session controls remain roadmap items and must be completed before describing the platform as fully production-ready.
