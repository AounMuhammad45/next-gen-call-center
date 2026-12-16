# NEXTGEN DIALER — Testing & Quality Control Report

**Date:** 2026-12-15
**Environment:** Windows 64-bit, Python 3.12.1, Node.js v22.23.5, FastAPI 0.115.6, SQLAlchemy 2.0.36, Alembic 1.14.0, Vite 6.4.6, TypeScript 5.7.2

---

## 1. Automated Backend Integration Tests (`pytest`)

Executed: `backend/.venv/Scripts/python.exe -m pytest -v tests/test_nextgen_dialer.py`
**Result:** **10 passed, 0 failed** (22.63s)

| # | Test Case | Scope Verified | Status |
|---|---|---|---|
| 1 | `test_01_health_and_public_plans` | `/health` endpoint, public Starter/Business/Enterprise plans | PASS |
| 2 | `test_02_company_registration_verification_and_login` | Multi-company onboarding (Company A & B), email verification, JWT login, `/auth/me` | PASS |
| 3 | `test_03_strict_multi_tenant_isolation` | Cross-tenant customer/campaign read & mutation blocked (404), Company Admin blocked from Super Admin APIs (403) | PASS |
| 4 | `test_04_subscription_limits_and_rbac` | Starter plan 5-agent limit enforced on backend (6th agent rejected with HTTP 402), Agent RBAC blocks billing & SIP trunk creation (403) | PASS |
| 5 | `test_05_crm_csv_import_export_and_dnc` | CSV lead import with intra-batch duplicate detection (3 imported, 1 duplicate skipped), DNC & consent flags, CSV export | PASS |
| 6 | `test_06_dialer_compliance_duplicate_prevention_and_asterisk_honesty` | Encrypted SIP trunk storage (no plaintext leak), offline agent blocked from lead claiming (409), DNC & revoked-consent leads skipped, duplicate lead assignment prevented (409), live call origination returns HTTP 503 when Asterisk is offline (never fakes calls), DNC direct dial blocked (403), Emergency Stop halts campaign | PASS |
| 7 | `test_07_inbound_routing_recordings_reports_and_websocket` | Skill-based inbound queue routing, recording permission enforcement (403 for agent on supervisor recording), analytics JSON + CSV export + PDF export (`%PDF`), authenticated tenant-isolated WebSocket `ws.connected` + `ping`/`pong` | PASS |
| 8 | `test_08_platform_owner_management_and_suspension` | Super Admin overview metrics, custom subscription plan creation, tenant suspension blocking login immediately (403), reactivation, safe-delete slug safeguard (400 on mismatch) | PASS |
| 9 | `test_09_advanced_call_recording_lifecycle_search_storage_retention_and_permissions` | Recording settings, consent blocking, manual start/stop, call_id search, secure audio streaming & download permission checks, cross-tenant 404 isolation, Super Admin access, storage stats, recording access audit logs, retention cleanup | PASS |
| 10 | `test_10_theme_preferences_company_default_and_global_search` | Company default Night Mode inheritance, per-user Dark Mode/language/timezone/date-time/sidebar/notification persistence across logins, strict tenant-isolated Global Search | PASS |

### Issues Found & Fixed During Testing
1. **Intra-CSV Duplicate Detection (`backend/app/api/v1/crm.py`)**: With `SessionLocal(autoflush=False)`, duplicate phone rows within the same CSV upload were not yet flushed when queried. Fixed by tracking `seen_phones` per upload batch in addition to the database query.
2. **Login Rate-Limit Bucket (`backend/app/core/middleware.py`)**: Login requests shared the general `:api` rate-limit bucket (`30/min`). Separated into a dedicated `:login` bucket so regular API traffic does not throttle logins.
3. **Frontend Vite `import.meta.env` Types (`frontend/src/vite-env.d.ts`)**: Added `/// <reference types="vite/client" />` to satisfy strict TypeScript compilation.

---

## 2. Database Migrations & Backup / Restore Verification

- **Alembic Migrations**: Generated initial migration covering all 29 normalized tables and indexes, and verified `alembic upgrade head` succeeded with exit code 0.
- **Backup & Restore Scripts**: Verified `scripts/backup.ps1` and `scripts/restore.ps1` successfully backed up and restored the local SQLite database. Production PostgreSQL scripts (`scripts/backup.sh`, `scripts/restore.sh`) are included for Docker VPS deployments.

---

## 3. Frontend TypeScript & Production Build Verification

- Executed `tsc --noEmit` -> **0 TypeScript errors**.
- Executed `vite build` -> **Succeeded** (2,193 modules transformed into `frontend/dist/`).

---

## 4. Infrastructure & Live Telephony Verification Boundaries (Transparency Notice)

- **Docker Deployment (`docker-compose.yml`)**: Docker Engine is not installed on this local Windows development host, so container builds and live PostgreSQL/Redis/Nginx container startup were not executed locally. All Dockerfiles, `docker-compose.yml`, `nginx/nginx.conf`, and `backend/sql/postgres_rls.sql` are written and ready for deployment on a Linux cloud VPS.
- **Live Asterisk PBX & SIP Trunk Calling**: No live Asterisk server or paid/authorized SIP trunk credentials exist in this local environment. Therefore, **live SIP/RTP voice call placement is NOT claimed as live-tested here**. The complete Asterisk ARI/AMI client (`backend/app/services/asterisk.py`), `SIP.js` WebRTC softphone (`frontend/src/components/Softphone.tsx`), and Asterisk PJSIP/dialplan/queue/HTTP/ARI/AMI configs (`asterisk/config/*`) are implemented, and the backend strictly returns HTTP 503 whenever Asterisk ARI is unreachable rather than simulating calls. Live telephony must be tested against your deployed Asterisk container and authorized SIP trunk credentials.
