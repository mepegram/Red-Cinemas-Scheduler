# Red Cinemas Workforce Platform

Red Cinemas is a full-stack employee scheduling and workforce management platform.

## Architecture

- Frontend: React, TypeScript, Vite, and Tailwind CSS
- Backend: Python, FastAPI, and SQLAlchemy
- Database: SQLite for local development, with PostgreSQL migration in mind
- Authentication: JWT bearer tokens and Argon2 password hashing
- Data validation: Pydantic
- Testing: pytest and FastAPI TestClient

See [architecture notes](docs/ARCHITECTURE.md) for the initial domain model and API plan.

## Backend setup

```powershell
cd backend
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"
Copy-Item .env.example .env
python -m uvicorn app.main:app --reload
```

The API will be available at `http://127.0.0.1:8000`. Interactive API documentation is at `http://127.0.0.1:8000/docs`.

## Frontend setup

```powershell
cd frontend
npm install
npm run dev
```

The frontend will be available at `http://127.0.0.1:5173`.

## Mobile and deployment

The interface adapts to phone-sized screens in mobile Safari and Chrome. For local development, Vite proxies `/api` requests to the backend on port 8000.

For deployment, serve the frontend and API over HTTPS. Either route `/api` from the frontend host to FastAPI, or set `VITE_API_URL` to the public API origin when building the frontend. If the frontend and API use different origins, set the backend's `CORS_ORIGINS` to the exact frontend origin. Do not use a `127.0.0.1` API URL in a deployed frontend; on a phone, that address points to the phone itself.
