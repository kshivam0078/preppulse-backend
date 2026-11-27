# PrepPulse — Local Major Project Edition

**PrepPulse: A Cloud-Integrated Student Performance Prediction and Preparation Analytics Platform for Competitive Examinations**

## Development decision

The Major Project will first be completed and evaluated locally using synthetic/sample data. AWS migration is deferred until the local application, research methodology, dataset evaluation and testing are complete. The codebase remains portable for a later AWS deployment.

## Local stack (XAMPP/WAMP-style workflow)

- **Dashboard:** Streamlit at `http://localhost:8501`
- **Backend/API:** FastAPI at `http://127.0.0.1:8000`
- **API explorer:** `http://127.0.0.1:8000/docs`
- **Database:** SQLite file `preppulse.db` in this project folder (no separate DB server needed)
- **ORM/schema:** SQLAlchemy + Alembic migrations
- **Authentication:** JWT + Argon2 password hashing
- **Demo data:** synthetic sample assessments, demo admin and teacher accounts

SQLite is intentionally used for the local phase: it is persistent, requires no WAMP/XAMPP database service and is easy to migrate to PostgreSQL later. The dashboard/API run as local web servers, so use the localhost URLs in your browser.

## Windows quick start

1. Install Python 3.11 or 3.12 (enable **Add Python to PATH**).
2. Extract this folder and open it in VS Code.
3. Double-click `setup_local.bat` once. It creates a virtual environment, installs packages, creates `.env`, initialises the local database and loads demo records.
4. Double-click `run_local.bat` whenever you want to start PrepPulse.
5. To stop, close both terminal windows named **PrepPulse API** and **PrepPulse Dashboard**.

### Local URLs

| Component | URL |
|---|---|
| Student performance dashboard | http://localhost:8501 |
| API root | http://127.0.0.1:8000 |
| Interactive API docs | http://127.0.0.1:8000/docs |
| Health check | http://127.0.0.1:8000/health |

### Demo login credentials

| Role | Email | Password |
|---|---|---|
| Admin | `admin@preppulse.local` | `PrepPulse@Admin2026` |
| Teacher | `teacher@preppulse.local` | `PrepPulse@Teacher2026` |

These accounts and all bundled student records are **synthetic demo data only**. Do not use these credentials or sample records for real student data. Change demo passwords before any non-demo use.

## Manual setup (optional)

```powershell
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
Copy-Item .env.example .env
python -m backend.seed_demo
```

Start API and dashboard in separate terminals:

```powershell
uvicorn backend.main:app --host 127.0.0.1 --port 8000 --reload
```

```powershell
streamlit run frontend/app.py --server.address 127.0.0.1
```

If PowerShell blocks activation, use `setup_local.bat` or run `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass` in that terminal.

## Current features

- Streamlit analytics dashboard with sample dataset and CSV upload
- Assessment validation, KPI summary, subject comparisons, score distribution, performance trend and weak-topic analysis
- FastAPI health and documentation endpoints
- SQLAlchemy models for users, students and assessment records
- Local SQLite persistence; PostgreSQL URL support retained for future migration
- JWT login, Argon2 password hashing and admin/teacher role checks
- Student and assessment CRUD API endpoints
- Alembic initial schema migration

## Local database

The database is created as `preppulse.db` in the project root. To reset the synthetic local database, stop both services, delete `preppulse.db`, then run:

```powershell
python -m backend.seed_demo
```

This deletes local records when you remove the database file. Back it up first if you have added anything you need.

## Tests

```powershell
pytest -q
```

## Research safeguards and limitations

- The bundled CSV and demo names are synthetic and must not be reported as real research evidence.
- Candidate public datasets (ASSISTments, Eedi, OULAD) need separate relevance, licence and schema review; they may not directly represent JEE/NEET.
- Predictive modelling is not enabled merely because sample data exists. First establish repeated observations, a defensible target, leakage-safe splits, baseline comparisons and held-out evaluation.
- The dashboard currently demonstrates CSV/sample analytics; full dashboard login and API-backed live database views are a subsequent development milestone.
- This is a local development build, not a public production deployment. Do not expose the local server to the internet or enter real personal data until the security and privacy review is complete.

## Later AWS migration (deferred)

The local SQLite database can be migrated to PostgreSQL (for example Amazon RDS), uploaded files can move to S3, and the API/dashboard can be deployed to AWS. That migration is deliberately postponed until the Major Project is validated locally. Keep secrets in `.env` locally and never commit them.
