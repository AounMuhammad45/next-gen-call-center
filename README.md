# NEXTGEN DIALER — Commercial Multi-Tenant Call Center Dialer

**Live Deployment (Vercel):** [https://next-gen-call-center.vercel.app](https://next-gen-call-center.vercel.app)

- **Welcome Screen:** https://next-gen-call-center.vercel.app
- **Agent Login:** https://next-gen-call-center.vercel.app/agent-login
- **Timeclock:** https://next-gen-call-center.vercel.app/timeclock
- **Administration:** https://next-gen-call-center.vercel.app/admin-login
- **API Docs (Swagger):** https://next-gen-call-center.vercel.app/docs

NEXTGEN DIALER is an enterprise, VICIdial-inspired, multi-tenant call center dialer platform built with **React + TypeScript + Tailwind CSS**, **Python FastAPI + SQLAlchemy + Alembic**, **PostgreSQL**, **Redis**, and **Asterisk PBX (PJSIP + WebRTC + ARI/AMI)**.

## Key Capabilities

- **True Multi-Tenant SaaS Isolation**: Every company (`Tenant`) has strict `tenant_id` isolation enforced in backend dependencies, database foreign keys, and PostgreSQL Row-Level Security (`backend/sql/postgres_rls.sql`).
- **4 Role-Specific Dashboards**:
  - **Super Admin / Platform Owner**: Company lifecycle (approve/suspend/activate/safe-delete), MRR/ARR revenue tracking, Starter/Business/Enterprise + custom plan builder, invoice & manual/sandbox payment recording, expiry alerts, system health (DB, Redis, WebSockets, Asterisk), platform audit logs, global config, announcements, and support desk.
  - **Company Admin**: Team/agent/supervisor management (with backend subscription seat limit enforcement), campaign & dialer controls, CRM & CSV import/export, SIP trunks & WebRTC extensions, inbound queues & IVR, recordings & retention, reports (CSV & PDF), billing, custom branding, and support tickets.
  - **Supervisor**: Live agent availability monitor (WebSocket-synced), campaign performance, queue monitoring, call dispositions, permitted recordings review, follow-ups, and team reports.
  - **Agent Desktop**: Ready/Pause/Break/Offline status controls, embedded `SIP.js` WebRTC softphone (dialpad, mute, hold/resume, transfer, hangup, live SIP registration state), preview/progressive lead queue, customer profile, notes, follow-ups, dispositions, and daily stats.
- **Compliance-First Dialer Engine**: Supports Manual, Preview, Progressive, and conservative Predictive dialing (abandon-rate guard + ready-agent ratio cap), Do Not Call (DNC) enforcement, customer consent verification, campaign calling schedules, duplicate lead-assignment prevention, and Emergency Stop.
- **Real Asterisk Telephony Integration**: ARI/AMI health monitoring, call origination, channel control (hold/resume/transfer/hangup), encrypted SIP credentials (Fernet), and full Asterisk PJSIP/WebRTC Docker configuration. Never fakes live SIP calls when Asterisk is disconnected.

## Quick Links

- [Installation Guide](docs/INSTALLATION_GUIDE.md)
- [Cloud VPS Deployment & SIP Networking Guide](docs/CLOUD_DEPLOYMENT_GUIDE.md)
- [Database Backup & Restore Guide](docs/BACKUP_AND_RESTORE_GUIDE.md)
- [Testing & Quality Control Report](docs/TESTING_REPORT.md)
