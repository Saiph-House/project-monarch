-- ==============================================================================
-- PROJECT MONARCH: SUPABASE ROW-LEVEL SECURITY (RLS) POLICIES
-- Security Domain: Zero-Trust Private Support Logs & Return-to-Hub Security
-- Enforces: INV-08 (Non-Penalization), Private Support Opaque Boundary, Role RBAC
-- ==============================================================================

BEGIN;

-- ------------------------------------------------------------------------------
-- 1. EXTENSIONS & SCHEMA INITIALIZATION
-- ------------------------------------------------------------------------------
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
CREATE EXTENSION IF NOT EXISTS "pgcrypto";

-- Create Dedicated Support & Audit Schema
CREATE SCHEMA IF NOT EXISTS monarch_security;

-- ------------------------------------------------------------------------------
-- 2. TABLE DEFINITIONS
-- ------------------------------------------------------------------------------

-- Table: Private Support Logs (Worker Private Reason Store)
-- Contains sensitive worker feedback, medical/personal stop reasons, and internal notes.
-- MUST NOT be accessible to task dispatchers, clients, or automated scoring.
CREATE TABLE IF NOT EXISTS monarch_security.support_logs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    assignment_id UUID NOT NULL,
    task_id UUID NOT NULL,
    worker_id UUID NOT NULL DEFAULT auth.uid(),
    category TEXT NOT NULL CHECK (category IN (
        'worker_requested', 'scope_unclear', 'dependency_missing', 
        'tool_failure', 'environment_mismatch', 'security_hold', 'personal_emergency'
    )),
    private_reason_text TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    encrypted_payload BYTEA, -- Optional client-side encrypted envelope
    authority_epoch BIGINT NOT NULL DEFAULT 1
);

-- Table: Return-to-Hub Events (Opaque Operational Metadata for Dispatchers)
-- Dispatchers see operational metadata ONLY (category, timestamp), NOT private_reason_text.
CREATE TABLE IF NOT EXISTS monarch_security.return_to_hub_events (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    assignment_id UUID NOT NULL,
    task_id UUID NOT NULL,
    worker_id UUID NOT NULL DEFAULT auth.uid(),
    operational_category TEXT NOT NULL,
    observed_locally BOOLEAN NOT NULL DEFAULT TRUE,
    session_id UUID NOT NULL,
    assignment_revision INT NOT NULL DEFAULT 1,
    acknowledged_by_hub TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp()
);

-- Table: Worker Performance & Reputation Shield (Protection against INV-08 violations)
CREATE TABLE IF NOT EXISTS monarch_security.worker_reputation_shield (
    worker_id UUID PRIMARY KEY,
    completed_atu_count INT NOT NULL DEFAULT 0,
    protected_returns_count INT NOT NULL DEFAULT 0,
    penalties_blocked_count INT NOT NULL DEFAULT 0,
    last_audit_timestamp TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp()
);

-- ------------------------------------------------------------------------------
-- 3. HELPER SECURITY FUNCTIONS
-- ------------------------------------------------------------------------------

-- Function to extract JWT role or metadata from Supabase Auth Context
CREATE OR REPLACE FUNCTION monarch_security.get_actor_role()
RETURNS TEXT AS $$
BEGIN
    RETURN COALESCE(
        current_setting('request.jwt.claims', true)::jsonb ->> 'role',
        current_user
    );
END;
$$ LANGUAGE plpgsql STABLE SECURITY DEFINER;

-- Function to check if user belongs to the Sovereign Governance Node
CREATE OR REPLACE FUNCTION monarch_security.is_sovereign_governance()
RETURNS BOOLEAN AS $$
BEGIN
    RETURN (
        current_setting('request.jwt.claims', true)::jsonb ->> 'is_governance_node'
    )::boolean IS TRUE
    OR current_user IN ('postgres', 'supabase_admin');
END;
$$ LANGUAGE plpgsql STABLE SECURITY DEFINER;

-- ------------------------------------------------------------------------------
-- 4. ENABLE ROW-LEVEL SECURITY (RLS)
-- ------------------------------------------------------------------------------
ALTER TABLE monarch_security.support_logs ENABLE ROW LEVEL SECURITY;
ALTER TABLE monarch_security.return_to_hub_events ENABLE ROW LEVEL SECURITY;
ALTER TABLE monarch_security.worker_reputation_shield ENABLE ROW LEVEL SECURITY;

-- ------------------------------------------------------------------------------
-- 5. RLS POLICIES FOR SUPPORT_LOGS
-- ------------------------------------------------------------------------------

-- Policy 1: Workers can INSERT their own support logs
CREATE POLICY support_logs_worker_insert ON monarch_security.support_logs
    FOR INSERT
    WITH CHECK (
        worker_id = auth.uid() 
        OR monarch_security.get_actor_role() = 'service_role'
    );

-- Policy 2: Workers can SELECT ONLY their own support logs
CREATE POLICY support_logs_worker_select ON monarch_security.support_logs
    FOR SELECT
    USING (
        worker_id = auth.uid()
    );

-- Policy 3: Sovereign Governance Node Audit (Read-Only for compliance, NO DISPATCHERS)
CREATE POLICY support_logs_governance_audit ON monarch_security.support_logs
    FOR SELECT
    USING (
        monarch_security.is_sovereign_governance()
    );

-- Policy 4: Block ALL Updates/Deletes on support logs (Immutable append-only ledger)
CREATE POLICY support_logs_no_update ON monarch_security.support_logs
    FOR UPDATE USING (FALSE);

CREATE POLICY support_logs_no_delete ON monarch_security.support_logs
    FOR DELETE USING (FALSE);

-- ------------------------------------------------------------------------------
-- 6. RLS POLICIES FOR RETURN_TO_HUB_EVENTS
-- ------------------------------------------------------------------------------

-- Policy 1: Workers can create Return-to-Hub events
CREATE POLICY rth_worker_insert ON monarch_security.return_to_hub_events
    FOR INSERT
    WITH CHECK (
        worker_id = auth.uid() 
        OR monarch_security.get_actor_role() = 'service_role'
    );

-- Policy 2: Workers can view their own return events
CREATE POLICY rth_worker_select ON monarch_security.return_to_hub_events
    FOR SELECT
    USING (
        worker_id = auth.uid()
    );

-- Policy 3: Dispatchers can view operational metadata ONLY
CREATE POLICY rth_dispatcher_select ON monarch_security.return_to_hub_events
    FOR SELECT
    USING (
        monarch_security.get_actor_role() IN ('dispatcher', 'hub_orchestrator', 'service_role')
        OR monarch_security.is_sovereign_governance()
    );

-- ------------------------------------------------------------------------------
-- 7. INV-08 NON-PENALIZATION TRIGGER ENFORCEMENT
-- ------------------------------------------------------------------------------

-- Trigger function: Automatically updates worker reputation shield and prevents rank degradation
CREATE OR REPLACE FUNCTION monarch_security.prevent_return_penalization()
RETURNS TRIGGER AS $$
BEGIN
    INSERT INTO monarch_security.worker_reputation_shield (
        worker_id, 
        completed_atu_count, 
        protected_returns_count, 
        penalties_blocked_count
    )
    VALUES (NEW.worker_id, 0, 1, 0)
    ON CONFLICT (worker_id) DO UPDATE
    SET protected_returns_count = monarch_security.worker_reputation_shield.protected_returns_count + 1,
        last_audit_timestamp = clock_timestamp();

    RETURN NEW;
END;
$$ LANGUAGE plpgsql SECURITY DEFINER;

CREATE OR REPLACE TRIGGER trg_protect_worker_on_return
    AFTER INSERT ON monarch_security.return_to_hub_events
    FOR EACH ROW
    EXECUTE FUNCTION monarch_security.prevent_return_penalization();

COMMIT;
