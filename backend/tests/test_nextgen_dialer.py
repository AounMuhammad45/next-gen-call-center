import io
import os
import tempfile
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

# Configure isolated test database before importing app
_TEST_DB = os.path.join(tempfile.gettempdir(), "nextgen_dialer_test.db")
if os.path.exists(_TEST_DB):
    os.remove(_TEST_DB)

os.environ["DATABASE_URL"] = f"sqlite:///{_TEST_DB}"
os.environ["APP_ENV"] = "test"
os.environ["ASTERISK_ENABLED"] = "false"
os.environ["RATE_LIMIT_REQUESTS"] = "10000"

from app.core.config import settings  # noqa: E402
from app.db.session import Base, SessionLocal, engine  # noqa: E402
from app.db.seed import seed_database  # noqa: E402
from app.main import app  # noqa: E402
from app.models.telephony import Call, CallRecording  # noqa: E402


@pytest.fixture(scope="module")
def client():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        seed_database(db)
    finally:
        db.close()

    with TestClient(app) as c:
        yield c


def auth_header(token: str):
    return {"Authorization": f"Bearer {token}"}


def login(client: TestClient, email: str, password: str) -> str:
    r = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, r.text
    return r.json()["access_token"]


def test_01_health_check(client: TestClient):
    h = client.get("/health")
    assert h.status_code == 200
    assert h.json()["status"] == "ok"


def test_02_company_registration_verification_and_login(client: TestClient):
    # Register Company A (direct registration, no subscription required)
    reg_a = client.post(
        "/api/v1/auth/register-company",
        json={
            "company_name": "Alpha Telecom Corp",
            "business_email": "info@alpha.example.com",
            "admin_full_name": "Alice Admin",
            "admin_email": "alice@alpha.example.com",
            "admin_password": "Password123!",
        },
    )
    assert reg_a.status_code == 201, reg_a.text
    assert reg_a.json()["status"] == "active"
    token_ver = reg_a.json()["email_verification_token"]
    ver = client.post("/api/v1/auth/verify-email", json={"token": token_ver})
    assert ver.status_code == 200

    # Register Company B
    reg_b = client.post(
        "/api/v1/auth/register-company",
        json={
            "company_name": "Beta Support LLC",
            "business_email": "info@beta.example.com",
            "admin_full_name": "Bob Admin",
            "admin_email": "bob@beta.example.com",
            "admin_password": "Password123!",
        },
    )
    assert reg_b.status_code == 201, reg_b.text

    tok_a = login(client, "alice@alpha.example.com", "Password123!")
    me_a = client.get("/api/v1/auth/me", headers=auth_header(tok_a))
    assert me_a.status_code == 200
    assert me_a.json()["user"]["is_email_verified"] is True
    assert me_a.json()["tenant"]["name"] == "Alpha Telecom Corp"


def test_03_strict_multi_tenant_isolation(client: TestClient):
    tok_a = login(client, "alice@alpha.example.com", "Password123!")
    tok_b = login(client, "bob@beta.example.com", "Password123!")

    # Company A creates customer, campaign, SIP provider
    cust_a = client.post(
        "/api/v1/crm/customers",
        headers=auth_header(tok_a),
        json={"first_name": "Secret", "last_name": "AlphaClient", "phone": "+15550001111"},
    )
    assert cust_a.status_code == 201
    cust_a_id = cust_a.json()["id"]

    camp_a = client.post(
        "/api/v1/campaigns",
        headers=auth_header(tok_a),
        json={"name": "Alpha Private Campaign", "dialing_mode": "preview"},
    )
    assert camp_a.status_code == 201
    camp_a_id = camp_a.json()["id"]

    # Company B MUST NOT see or access Company A's customer or campaign
    b_customers = client.get("/api/v1/crm/customers", headers=auth_header(tok_b)).json()
    assert all(c["id"] != cust_a_id for c in b_customers)

    b_get_a = client.get(f"/api/v1/crm/customers/{cust_a_id}", headers=auth_header(tok_b))
    assert b_get_a.status_code == 404

    b_activate_a = client.post(f"/api/v1/campaigns/{camp_a_id}/activate", headers=auth_header(tok_b))
    assert b_activate_a.status_code == 404

    # Company Admin MUST NOT access Platform Owner endpoints
    assert client.get("/api/v1/platform/overview", headers=auth_header(tok_a)).status_code == 403


def test_04_unlimited_agents_and_rbac(client: TestClient):
    tok_a = login(client, "alice@alpha.example.com", "Password123!")

    # No subscription limit: creating 6 agents succeeds cleanly
    agent_ids = []
    for i in range(1, 7):
        r = client.post(
            "/api/v1/company/users",
            headers=auth_header(tok_a),
            json={
                "full_name": f"Agent {i}",
                "email": f"agent{i}@alpha.example.com",
                "password": "Password123!",
                "role": "agent",
                "skills": ["sales"],
            },
        )
        assert r.status_code == 201, r.text
        agent_ids.append(r.json()["profile_id"])

    # Create a Supervisor for Company A
    sup = client.post(
        "/api/v1/company/users",
        headers=auth_header(tok_a),
        json={
            "full_name": "Sam Supervisor",
            "email": "sup@alpha.example.com",
            "password": "Password123!",
            "role": "supervisor",
            "team_name": "Outbound Team",
        },
    )
    assert sup.status_code == 201

    # Verify Agent RBAC: Agent cannot create SIP providers or access company audit logs
    tok_agent1 = login(client, "agent1@alpha.example.com", "Password123!")
    assert client.get("/api/v1/company/audit-logs", headers=auth_header(tok_agent1)).status_code == 403
    assert (
        client.post(
            "/api/v1/telephony/sip-providers",
            headers=auth_header(tok_agent1),
            json={
                "name": "Unauthorized",
                "host": "sip.example.com",
                "username": "u",
                "password": "secretpassword",
                "verified_caller_id": "+15551112222",
            },
        ).status_code
        == 403
    )


def test_05_crm_csv_import_export_and_dnc(client: TestClient):
    tok_a = login(client, "alice@alpha.example.com", "Password123!")
    camps = client.get("/api/v1/campaigns", headers=auth_header(tok_a)).json()
    camp_id = camps[0]["id"]

    csv_content = (
        "first_name,last_name,email,phone,consent_status,dnc\n"
        "John,Doe,john@example.com,+15552223333,granted,false\n"
        "John,Dup,john2@example.com,+15552223333,granted,false\n"
        "Jane,Dnc,jane@example.com,+15552224444,granted,true\n"
        "NoConsent,User,nc@example.com,+15552225555,revoked,false\n"
    )
    imp = client.post(
        f"/api/v1/crm/leads/import-csv?campaign_id={camp_id}",
        headers=auth_header(tok_a),
        files={"file": ("leads.csv", io.BytesIO(csv_content.encode("utf-8")), "text/csv")},
    )
    assert imp.status_code == 200, imp.text
    assert imp.json()["imported"] == 3
    assert imp.json()["duplicates_skipped"] == 1

    exp = client.get(f"/api/v1/crm/leads/export-csv?campaign_id={camp_id}", headers=auth_header(tok_a))
    assert exp.status_code == 200
    assert "+15552223333" in exp.text


def test_06_dialer_compliance_duplicate_prevention_and_asterisk_honesty(client: TestClient):
    tok_a = login(client, "alice@alpha.example.com", "Password123!")
    tok_agent1 = login(client, "agent1@alpha.example.com", "Password123!")
    tok_agent2 = login(client, "agent2@alpha.example.com", "Password123!")

    # Configure SIP provider & extension (credentials encrypted)
    sip = client.post(
        "/api/v1/telephony/sip-providers",
        headers=auth_header(tok_a),
        json={
            "name": "Primary Authorized Trunk",
            "host": "sip.authorized.example.com",
            "username": "alpha_trunk",
            "password": "SuperSecretSipPassword!",
            "verified_caller_id": "+15559990000",
        },
    )
    assert sip.status_code == 201
    # Ensure plaintext password is never returned
    providers = client.get("/api/v1/telephony/sip-providers", headers=auth_header(tok_a)).json()
    assert "SuperSecretSipPassword!" not in str(providers)
    assert providers[0]["credentials_encrypted"] is True

    ext = client.post(
        "/api/v1/telephony/extensions",
        headers=auth_header(tok_a),
        json={"extension_number": "1001", "sip_secret": "ExtSecretPass123!"},
    )
    assert ext.status_code == 201

    # Assign agents to campaign and activate it
    camps = client.get("/api/v1/campaigns", headers=auth_header(tok_a)).json()
    camp_id = camps[0]["id"]
    agents = client.get("/api/v1/company/agents", headers=auth_header(tok_a)).json()
    client.post(
        f"/api/v1/campaigns/{camp_id}/agents",
        headers=auth_header(tok_a),
        json={"ids": [a["id"] for a in agents[:2]]},
    )
    assert client.post(f"/api/v1/campaigns/{camp_id}/activate", headers=auth_header(tok_a)).status_code == 200

    # Unavailable agent (offline) MUST be prevented from claiming leads
    denied = client.post(
        "/api/v1/dialer/preview/next",
        headers=auth_header(tok_agent1),
        json={"campaign_id": camp_id, "ignore_schedule": True},
    )
    assert denied.status_code == 409

    # Set both agents Ready
    assert client.post("/api/v1/dialer/agent/status", headers=auth_header(tok_agent1), json={"status": "ready"}).status_code == 200
    assert client.post("/api/v1/dialer/agent/status", headers=auth_header(tok_agent2), json={"status": "ready"}).status_code == 200

    # Agent 1 claims the ONLY compliant lead (+15552223333); DNC & revoked-consent leads MUST be skipped!
    claimed = client.post(
        "/api/v1/dialer/preview/next",
        headers=auth_header(tok_agent1),
        json={"campaign_id": camp_id, "ignore_schedule": True},
    )
    assert claimed.status_code == 200, claimed.text
    assert claimed.json()["lead"]["phone"] == "+15552223333"

    # Agent 2 MUST NOT receive the same lead (duplicate assignment prevention) nor DNC/no-consent leads
    claimed2 = client.post(
        "/api/v1/dialer/preview/next",
        headers=auth_header(tok_agent2),
        json={"campaign_id": camp_id, "ignore_schedule": True},
    )
    assert claimed2.status_code == 409

    # Originating a real call when Asterisk is disabled MUST return 503 (never fake a real call!)
    orig = client.post(
        "/api/v1/dialer/calls/originate",
        headers=auth_header(tok_agent1),
        json={"destination": "+15552223333", "campaign_id": camp_id, "dial_mode": "manual"},
    )
    assert orig.status_code == 503

    # Originating a call to a DNC number MUST be blocked with 403
    dnc_call = client.post(
        "/api/v1/dialer/calls/originate",
        headers=auth_header(tok_agent1),
        json={"destination": "+15552224444", "dial_mode": "manual"},
    )
    assert dnc_call.status_code == 403

    # Emergency Stop immediately halts campaign
    estop = client.post(f"/api/v1/campaigns/{camp_id}/emergency-stop", headers=auth_header(tok_a))
    assert estop.status_code == 200
    assert estop.json()["status"] == "emergency_stopped"


def test_07_inbound_routing_recordings_reports_and_websocket(client: TestClient):
    tok_a = login(client, "alice@alpha.example.com", "Password123!")
    tok_agent1 = login(client, "agent1@alpha.example.com", "Password123!")

    # Create Inbound Queue & route call
    q = client.post(
        "/api/v1/telephony/queues",
        headers=auth_header(tok_a),
        json={
            "name": "Sales Inbound",
            "routing_strategy": "skill_based",
            "required_skill": "sales",
            "business_hours_start": "00:00",
            "business_hours_end": "23:59",
        },
    )
    assert q.status_code == 201
    queue_id = q.json()["id"]

    routed = client.post(
        "/api/v1/dialer/inbound/route",
        headers=auth_header(tok_a),
        json={"queue_id": queue_id, "caller_number": "+15558887777"},
    )
    assert routed.status_code == 200
    assert routed.json()["routed_agent_id"] is not None
    assert routed.json()["routing_reason"] == "skill_based"
    call_id = routed.json()["call_id"]

    # Test Recording Permissions: create a supervisor-level recording and verify agent is denied
    db = SessionLocal()
    try:
        call_obj = db.query(Call).filter(Call.id == call_id).first()
        rec = CallRecording(
            tenant_id=call_obj.tenant_id,
            call_id=call_obj.id,
            file_name="test_call.wav",
            file_path="/tmp/nonexistent.wav",
            duration_seconds=42,
            consent_verified=True,
            access_level="supervisor",
        )
        db.add(rec)
        db.commit()
        rec_id = rec.id
    finally:
        db.close()

    assert client.get(f"/api/v1/dialer/recordings/{rec_id}/stream", headers=auth_header(tok_agent1)).status_code == 403

    # Reports JSON, CSV, and PDF exports
    rep = client.get("/api/v1/reports/analytics?granularity=daily", headers=auth_header(tok_a))
    assert rep.status_code == 200
    assert rep.json()["summary"]["total_calls"] >= 1

    rep_csv = client.get("/api/v1/reports/export/csv", headers=auth_header(tok_a))
    assert rep_csv.status_code == 200
    assert "NEXTGEN DIALER" in rep_csv.text

    rep_pdf = client.get("/api/v1/reports/export/pdf", headers=auth_header(tok_a))
    assert rep_pdf.status_code == 200
    assert rep_pdf.content.startswith(b"%PDF")

    # WebSocket real-time communication test
    with client.websocket_connect(f"/ws?token={tok_agent1}") as ws:
        hello = ws.receive_json()
        assert hello["event"] == "ws.connected"
        ws.send_json({"type": "ping"})
        pong = ws.receive_json()
        assert pong["event"] == "pong"


def test_08_platform_owner_management_and_suspension(client: TestClient):
    tok_owner = login(client, settings.SUPER_ADMIN_EMAIL, settings.SUPER_ADMIN_PASSWORD)

    ov = client.get("/api/v1/platform/overview", headers=auth_header(tok_owner))
    assert ov.status_code == 200
    assert ov.json()["companies"]["total"] >= 2

    # Suspend Company B and verify Company B admin is blocked immediately
    companies = client.get("/api/v1/platform/companies", headers=auth_header(tok_owner)).json()
    beta = next(c for c in companies if c["name"] == "Beta Support LLC")
    assert client.post(f"/api/v1/platform/companies/{beta['id']}/suspend", headers=auth_header(tok_owner)).status_code == 200

    blocked_login = client.post(
        "/api/v1/auth/login",
        json={"email": "bob@beta.example.com", "password": "Password123!"},
    )
    assert blocked_login.status_code == 403

    # Reactivate Company B
    assert client.post(f"/api/v1/platform/companies/{beta['id']}/activate", headers=auth_header(tok_owner)).status_code == 200
    assert login(client, "bob@beta.example.com", "Password123!")

    # Verify safe-delete safeguard rejects wrong slug
    bad_del = client.request(
        "DELETE",
        f"/api/v1/platform/companies/{beta['id']}",
        headers=auth_header(tok_owner),
        json={"confirm_slug": "wrong-slug"},
    )
    assert bad_del.status_code == 400


def test_09_advanced_call_recording_lifecycle_search_storage_retention_and_permissions(client: TestClient):
    tok_a = login(client, "alice@alpha.example.com", "Password123!")
    tok_b = login(client, "bob@beta.example.com", "Password123!")
    tok_agent1 = login(client, "agent1@alpha.example.com", "Password123!")
    tok_owner = login(client, settings.SUPER_ADMIN_EMAIL, settings.SUPER_ADMIN_PASSWORD)

    # 1. Configure recording retention & privacy settings
    upd = client.patch(
        "/api/v1/recordings/settings",
        headers=auth_header(tok_a),
        json={
            "recording_retention_days": 60,
            "require_recording_consent": True,
            "auto_record_calls": True,
            "allow_manual_recording": True,
            "allow_agent_recording_download": False,
        },
    )
    assert upd.status_code == 200

    calls = client.get("/api/v1/dialer/calls", headers=auth_header(tok_a)).json()
    assert len(calls) >= 1
    call_id = calls[0]["id"]

    # 2. Consent enforcement blocks recording without verified consent
    blocked = client.post(
        "/api/v1/recordings/start",
        headers=auth_header(tok_a),
        json={"call_id": call_id, "recording_mode": "manual", "consent_verified": False},
    )
    assert blocked.status_code == 403

    # 3. Start manual recording with verified consent
    started = client.post(
        "/api/v1/recordings/start",
        headers=auth_header(tok_a),
        json={
            "call_id": call_id,
            "recording_mode": "manual",
            "consent_verified": True,
            "consent_notice_played": True,
            "access_level": "agent",
        },
    )
    assert started.status_code == 201, started.text
    rec_id = started.json()["id"]
    assert started.json()["status"] == "recording"

    # Write a real minimal WAV file to the secure recording path so stream & download work end-to-end
    db = SessionLocal()
    try:
        rec_obj = db.query(CallRecording).filter(CallRecording.id == rec_id).first()
        os.makedirs(os.path.dirname(rec_obj.file_path), exist_ok=True)
        with open(rec_obj.file_path, "wb") as f:
            f.write(b"RIFF\x24\x00\x00\x00WAVEfmt \x10\x00\x00\x00\x01\x00\x01\x00\x40\x1f\x00\x00\x80\x3e\x00\x00\x02\x00\x10\x00data\x00\x00\x00\x00")
    finally:
        db.close()

    # 4. Stop recording
    stopped = client.post(f"/api/v1/recordings/{rec_id}/stop", headers=auth_header(tok_a))
    assert stopped.status_code == 200
    assert stopped.json()["status"] == "completed"
    assert stopped.json()["file_size_bytes"] > 0

    # 5. Search recordings by call_id
    found = client.get(f"/api/v1/recordings?call_id={call_id[:8]}", headers=auth_header(tok_a)).json()
    assert any(r["id"] == rec_id for r in found)

    # 6. Secure stream & download + permission checks + cross-tenant isolation
    stream = client.get(f"/api/v1/recordings/{rec_id}/stream", headers=auth_header(tok_a))
    assert stream.status_code == 200
    assert stream.content.startswith(b"RIFF")

    dl_admin = client.get(f"/api/v1/recordings/{rec_id}/download", headers=auth_header(tok_a))
    assert dl_admin.status_code == 200

    # Agent download disabled by company policy -> 403
    dl_agent = client.get(f"/api/v1/recordings/{rec_id}/download", headers=auth_header(tok_agent1))
    assert dl_agent.status_code == 403

    # Cross-tenant isolation: Company B gets 404
    assert client.get(f"/api/v1/recordings/{rec_id}/stream", headers=auth_header(tok_b)).status_code == 404

    # Super Admin has platform-level authorized access
    assert client.get(f"/api/v1/recordings/{rec_id}/stream", headers=auth_header(tok_owner)).status_code == 200

    # 7. Storage monitoring & recording audit logs
    stats = client.get("/api/v1/recordings/storage/stats", headers=auth_header(tok_a))
    assert stats.status_code == 200
    assert stats.json()["total_recordings"] >= 1
    assert stats.json()["retention_days"] == 60

    logs = client.get("/api/v1/recordings/audit-logs", headers=auth_header(tok_a)).json()
    actions = {l["action"] for l in logs}
    assert {"recording.started", "recording.stopped", "recording.played", "recording.downloaded"}.issubset(actions)

    # 8. Retention policy cleanup purges expired recordings
    db = SessionLocal()
    try:
        rec_obj = db.query(CallRecording).filter(CallRecording.id == rec_id).first()
        rec_obj.retention_until = datetime.now(timezone.utc) - timedelta(days=1)
        db.commit()
    finally:
        db.close()

    cleanup = client.post("/api/v1/recordings/retention/cleanup", headers=auth_header(tok_a))
    assert cleanup.status_code == 200
    assert cleanup.json()["purged_count"] >= 1


def test_10_theme_preferences_company_default_and_global_search(client: TestClient):
    tok_a = login(client, "alice@alpha.example.com", "Password123!")
    tok_b = login(client, "bob@beta.example.com", "Password123!")
    tok_agent1 = login(client, "agent1@alpha.example.com", "Password123!")

    # Company Admin configures Night Mode as company default theme
    assert (
        client.patch(
            "/api/v1/company/settings",
            headers=auth_header(tok_a),
            json={"default_theme": "night"},
        ).status_code
        == 200
    )

    # Agent inherits company default theme ("night")
    me_agent = client.get("/api/v1/auth/me", headers=auth_header(tok_agent1)).json()
    assert me_agent["preferences"]["company_default_theme"] == "night"
    assert me_agent["preferences"]["effective_theme"] == "night"

    # Agent saves personal theme ("dark"), language, timezone, date/time format, sidebar collapsed, notification prefs
    upd_prefs = client.patch(
        "/api/v1/preferences/me",
        headers=auth_header(tok_agent1),
        json={
            "theme_preference": "dark",
            "language": "es",
            "timezone": "America/New_York",
            "date_format": "MM/DD/YYYY",
            "time_format": "12h",
            "sidebar_collapsed": True,
            "notification_preferences": {"call_alerts": True, "sound_enabled": False},
        },
    )
    assert upd_prefs.status_code == 200
    assert upd_prefs.json()["effective_theme"] == "dark"
    assert upd_prefs.json()["language"] == "es"
    assert upd_prefs.json()["sidebar_collapsed"] is True

    # Verify restored after re-login
    tok_agent1_new = login(client, "agent1@alpha.example.com", "Password123!")
    me_after = client.get("/api/v1/auth/me", headers=auth_header(tok_agent1_new)).json()
    assert me_after["preferences"]["effective_theme"] == "dark"
    assert me_after["preferences"]["timezone"] == "America/New_York"

    # Global search is strictly tenant-isolated
    srch_a = client.get("/api/v1/search?q=Alpha", headers=auth_header(tok_a)).json()
    assert len(srch_a["campaigns"]) >= 1
    srch_b = client.get("/api/v1/search?q=Alpha", headers=auth_header(tok_b)).json()
    assert len(srch_b["campaigns"]) == 0


def test_11_realtime_monitoring_check(client: TestClient):
    tok_owner = login(client, settings.SUPER_ADMIN_EMAIL, settings.SUPER_ADMIN_PASSWORD)
    tok_a = login(client, "alice@alpha.example.com", "Password123!")
    tok_agent1 = login(client, "agent1@alpha.example.com", "Password123!")

    # Super Admin gets platform-wide live check
    r_owner = client.get("/api/v1/monitoring/live", headers=auth_header(tok_owner))
    assert r_owner.status_code == 200, r_owner.text
    assert r_owner.json()["scope"] == "platform"
    assert r_owner.json()["checks"]["database"]["status"] == "healthy"
    assert r_owner.json()["checks"]["database"]["latency_ms"] >= 0

    # Company Admin gets tenant-scoped live check
    r_comp = client.get("/api/v1/monitoring/live", headers=auth_header(tok_a))
    assert r_comp.status_code == 200
    assert r_comp.json()["scope"] == "tenant"
    assert "live_metrics" in r_comp.json()

    # Agent is not allowed to access admin/supervisor monitoring check
    assert client.get("/api/v1/monitoring/live", headers=auth_header(tok_agent1)).status_code == 403


def test_12_add_agent_by_agent_id_and_login_with_agent_id(client: TestClient):
    tok_a = login(client, "alice@alpha.example.com", "Password123!")

    # Create agent using ONLY Agent Name, Agent ID (agent_code), and Agent Password
    created = client.post(
        "/api/v1/company/users",
        headers=auth_header(tok_a),
        json={
            "full_name": "Ali Agent",
            "agent_code": "AGT-777",
            "password": "AgentPass123",
            "role": "agent",
        },
    )
    assert created.status_code == 201, created.text
    assert created.json()["agent_code"] == "AGT-777"

    # Login directly using Agent ID ("AGT-777") + Password
    login_res = client.post(
        "/api/v1/auth/login",
        json={"email": "AGT-777", "password": "AgentPass123"},
    )
    assert login_res.status_code == 200, login_res.text
    assert login_res.json()["user"]["role"] == "agent"

    # Verify agent state exposes agent_code
    tok_agent = login_res.json()["access_token"]
    st = client.get("/api/v1/dialer/agent/state", headers=auth_header(tok_agent))
    assert st.status_code == 200
    assert st.json()["agent"]["agent_code"] == "AGT-777"


def test_13_timeclock_clock_in_and_clock_out(client: TestClient):
    # Check status for Agent AGT-777
    st = client.post(
        "/api/v1/auth/timeclock",
        json={"identifier": "AGT-777", "password": "AgentPass123", "action": "status"},
    )
    assert st.status_code == 200, st.text
    assert st.json()["clocked_in"] is False

    # Clock In
    ci = client.post(
        "/api/v1/auth/timeclock",
        json={"identifier": "AGT-777", "password": "AgentPass123", "action": "clock_in"},
    )
    assert ci.status_code == 200
    assert ci.json()["clocked_in"] is True
    assert ci.json()["punches"][0]["action"] == "CLOCK IN"

    # Clock Out
    co = client.post(
        "/api/v1/auth/timeclock",
        json={"identifier": "AGT-777", "password": "AgentPass123", "action": "clock_out"},
    )
    assert co.status_code == 200
    assert co.json()["clocked_in"] is False
    assert co.json()["punches"][0]["action"] == "CLOCK OUT"
