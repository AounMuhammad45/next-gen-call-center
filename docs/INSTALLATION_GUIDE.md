# NEXTGEN DIALER — Installation Guide

## 1. Local Development Setup (Windows / Linux / macOS)

### Backend (Python 3.12 + FastAPI)
```bash
cd backend
python -m venv .venv
# Windows:
.venv\Scripts\activate
# Linux/macOS:
source .venv/bin/activate

pip install -r requirements.txt
alembic upgrade head
uvicorn app.main:app --reload --port 8000
```
The backend automatically seeds default roles, permissions, Starter/Business/Enterprise subscription plans, and the initial Platform Owner (`owner@nextgendialer.com` / `NextGenOwner!2026` — change immediately in `.env`).

### Frontend (Node 22 + React + Vite)
```bash
cd frontend
npm install
npm run dev
```
Open `http://localhost:5173`. API requests to `/api/v1` and `/ws` are proxied to `http://127.0.0.1:8000`.

## 2. Production Docker Setup

```bash
cp .env.example .env
# Edit .env with strong SECRET_KEY, ENCRYPTION_KEY, POSTGRES_PASSWORD, ASTERISK_* secrets
docker compose up -d --build
```
Apply optional PostgreSQL Row-Level Security defense-in-depth policies:
```bash
docker compose exec -T postgres psql -U nextgen -d nextgen_dialer < backend/sql/postgres_rls.sql
```
