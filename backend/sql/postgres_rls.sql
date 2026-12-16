-- PostgreSQL Row-Level Security (RLS) Defense-in-Depth Policies for NEXTGEN DIALER
-- Apply after running Alembic migrations on PostgreSQL:
--   psql "$DATABASE_URL" -f backend/sql/postgres_rls.sql
-- Application sessions set: SET LOCAL app.current_tenant_id = '<tenant-uuid>';

DO $$
DECLARE
    tbl TEXT;
    tenant_tables TEXT[] := ARRAY[
        'companies', 'subscriptions', 'invoices', 'payments',
        'supervisors', 'agents', 'sip_providers', 'sip_extensions',
        'customers', 'leads', 'customer_notes', 'follow_ups',
        'campaigns', 'campaign_agents', 'campaign_supervisors',
        'call_queues', 'ivr_configurations',
        'call_dispositions', 'calls', 'call_events', 'call_recordings',
        'support_tickets'
    ];
BEGIN
    FOREACH tbl IN ARRAY tenant_tables LOOP
        EXECUTE format('ALTER TABLE %I ENABLE ROW LEVEL SECURITY', tbl);
        EXECUTE format('DROP POLICY IF EXISTS tenant_isolation_policy ON %I', tbl);
        EXECUTE format(
            'CREATE POLICY tenant_isolation_policy ON %I
             USING (
                 current_setting(''app.current_tenant_id'', true) IS NULL
                 OR current_setting(''app.current_tenant_id'', true) = ''''
                 OR tenant_id = current_setting(''app.current_tenant_id'', true)
             )',
            tbl
        );
    END LOOP;
END $$;
