# Red Cinemas Architecture

## Folder structure

```text
backend/
  app/
    api/
      routers/
    core/
    db/
    models/
    schemas/
    services/
  migrations/
  tests/
frontend/
  src/
    components/
    features/
      auth/
      employees/
      dashboard/
    lib/
```

This structure separates transport, domain models, persistence, and reusable UI features. SQLAlchemy models remain independent of SQLite-specific behavior so PostgreSQL can replace SQLite later.

## Initial database models

| Model | Key relationships |
| --- | --- |
| User | One-to-one with EmployeeProfile; role is MANAGER or EMPLOYEE |
| EmployeeProfile | Belongs to an optional User; has positions and invitations |
| Position | Many-to-many with EmployeeProfile |
| EmployeeInvitation | Single-use manager-generated code linked to an employee profile |
| Schedule | One draft or published schedule per Sunday-starting week |
| Shift | Assigned or open employee/position slot with local start/end times; Manager-position shifts must be assigned |
| OperatingHours | Recurring opening and closing times for each weekday |
| OperatingHoursOverride | Date-specific hours or closure for holidays and special weeks |
| Holiday | Named date, including generated general holidays and manager-added dates |
| AvailabilityRule | Employee's recurring weekly available windows; no times means open availability |
| TimeOffRequest | Employee date-range request reviewed by a manager |
| ShiftTradeRequest | Employee shift offer or swap accepted by a coworker and reviewed by a manager |
| OpenShiftRequest | Employee request for a posted Concessions or Ushers shift, reviewed by a manager |

Later scheduling entities include Schedule, Shift, AvailabilityRule, AvailabilityException, TimeOffRequest, ShiftTrade, Notification, and AuditLog.

## Initial REST API

| Method | Endpoint | Purpose |
| --- | --- | --- |
| POST | `/api/auth/login` | Authenticate an account and return a JWT |
| POST | `/api/auth/register` | Register an employee through a valid invitation |
| GET | `/api/auth/me` | Return the authenticated user's profile |
| POST | `/api/employees` | Manager creates an employee profile |
| GET | `/api/employees` | Manager lists employee profiles |
| GET | `/api/employees/{id}` | Authorized role retrieves an employee profile |
| POST | `/api/employees/{id}/invitations` | Manager creates a single-use invitation |
| GET | `/api/schedules?week_start=YYYY-MM-DD` | Manager loads or creates a weekly draft |
| GET | `/api/schedules/range?start_date=YYYY-MM-DD&end_date=YYYY-MM-DD` | Manager reads schedules for a month view |
| POST/PUT/DELETE | `/api/schedules/{id}/shifts` | Manager adds, edits, or removes draft shifts |
| POST | `/api/schedules/{id}/copy-next-week` | Manager copies a week's shifts into the next week only when that destination is empty |
| POST | `/api/schedules/{id}/publish` | Manager publishes the weekly schedule |
| POST | `/api/schedules/{id}/unpublish` | Manager returns a published week to draft |
| GET/PUT | `/api/me/availability` | Employee reads or updates recurring availability |
| GET | `/api/me/schedule?week_start=YYYY-MM-DD` | Employee sees published personal shifts and overlapping coworkers |
| GET | `/api/calendar?start_date=YYYY-MM-DD&end_date=YYYY-MM-DD` | Authenticated users see operating hours and named holidays |
| GET/PUT | `/api/operating-hours` | Manager reads or updates recurring weekly hours |
| GET/PUT | `/api/operating-hours/week?week_start=YYYY-MM-DD` | Manager reads or updates date-specific hours for a week |
| GET/POST/DELETE | `/api/holidays` and `/api/holidays/{id}` | Manager lists, adds, or removes custom holidays |
| GET | `/api/me/open-shifts` | Employee sees future open shifts matching their positions |
| GET | `/api/me/open-shift-requests` | Employee sees the status of their open-shift requests |
| POST | `/api/open-shifts/{id}/requests` | Employee requests an open shift |
| GET/PATCH | `/api/open-shift-requests` and `/api/open-shift-requests/{id}` | Manager reviews open-shift requests |
| GET/POST | `/api/me/shift-trades` | Employee views coworker offers and posts a shift offer or swap request |
| GET | `/api/me/shift-trades/available-shifts` | Employee lists future shifts eligible to offer or swap |
| GET | `/api/me/shift-trades/{id}/swap-options` | Employee lists their compatible shifts for an offered swap |
| PATCH | `/api/me/shift-trades/{id}/response` | Coworker accepts or declines a shift request |
| PATCH | `/api/me/shift-trades/{id}/cancel` | Requester cancels an open shift request |
| GET/PATCH | `/api/shift-trades` and `/api/shift-trades/{id}` | Manager reviews accepted shift offers and swaps |
| GET/POST | `/api/time-off` | Employee views requests or submits a request |
| PATCH | `/api/time-off/{id}` | Manager approves or denies a time-off request |

## Implementation roadmap

1. Establish architecture, SQLAlchemy models, authentication, invitations, and employee management.
2. Add weekly availability and manager-reviewed time-off workflows.
3. Build weekly schedule drafts, shift assignment, overlap checks, publication, and employee schedule views.
4. Add labor reporting and Excel/CSV import/export.
5. Integrate notifications, audits, and production hardening.

## Security boundaries

Authorization is enforced only in FastAPI dependencies and route checks. The frontend hides controls, but every protected endpoint independently verifies the JWT role and resource ownership. Invitation codes are stored as hashes and expire after a configurable period. Passwords are hashed with Argon2. Sensitive information such as manager-entered pay rates and private time-off reasons is excluded from employee-facing responses. The employee gross-pay estimate uses a rate saved only in that browser and does not send it to the API.
