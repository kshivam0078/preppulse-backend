# Deployment checklist

## Before first cloud test
- [ ] Create managed PostgreSQL instance
- [ ] Create API hosting service
- [ ] Configure DATABASE_URL, JWT_SECRET_KEY and ENVIRONMENT=production as secrets
- [ ] Apply reviewed Alembic migration `0001_initial`
- [ ] Verify `/health`, login, role permissions and CRUD flows
- [ ] Confirm backups and test restore
- [ ] Add HTTPS and allowed-origin policy
- [ ] Add rate limiting and audit logging
- [ ] Connect dashboard to API and add authenticated sessions
- [ ] Complete privacy/security review before using identifiable student data

## Free-tier caveats
Render free web services sleep after 15 minutes idle and have ephemeral filesystems. Render free Postgres expires after 30 days and has no backups, so use a separate managed database such as Neon and verify its current free-tier terms. Cloudflare R2 standard storage currently has a monthly free allowance. Free services can impose resource limits or change quotas. A free-tier demonstration is not equivalent to an SLA-backed production service.
