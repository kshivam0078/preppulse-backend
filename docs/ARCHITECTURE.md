# PrepPulse architecture — production foundation v1

```mermaid
flowchart TD
  U[Admin / Teacher] --> UI[Streamlit dashboard - current local CSV UI]
  U --> API[FastAPI REST API]
  API --> AUTH[JWT authentication + Argon2 password hashing]
  API --> ORM[SQLAlchemy data layer]
  ORM --> DB[(SQLite local / PostgreSQL cloud)]
  API --> AN[Analytics and validation]
  AN --> OUT[KPIs / subject summary / weak topics]
  API -. next phase .-> OBJ[Cloud object storage]
  API -. next phase .-> AUD[Audit events and monitoring]
```

## Deployment target (free-tier prototype)

Render API service + Neon PostgreSQL + Cloudflare R2 object storage. This is a proposed non-AWS stack; this source release does not provision or deploy those accounts. Free plans may sleep, have quotas, or change terms and are not a production uptime commitment.

## Security baseline implemented

- Passwords hashed with Argon2
- JWT expiry and protected API routes
- Admin/teacher authorization on student and assessment operations
- No public user registration endpoint
- Environment-based secrets
- SQLAlchemy parameterized ORM operations
- Pydantic input validation

## Required before real student data

TLS/HTTPS, managed secrets, migration pipeline, rate limiting, audit logs, backup/restore drills, data retention policy, privacy notice/consent, least-privilege DB credentials, security testing, and dashboard authentication.
