-- =====================================================================
-- Project Monarch / Wake-Mux Hopper Task Queue Schema Migration
-- Component: PostgreSQL pgmq Backplane & Common Mutation Contract
-- Architecture: Layer 1 Ingestion Buffer -> Layer 3 Execution Lanes
-- =====================================================================

-- 1. Required Extensions
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
CREATE EXTENSION IF NOT EXISTS "pgcrypto";
CREATE EXTENSION IF NOT EXISTS "pgmq";
CREATE EXTENSION IF NOT EXISTS "vector";

-- 2. State & Topology Enumerations
DO $$ BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'task_status_enum') THEN
        CREATE TYPE task_status_enum AS ENUM (
            'pending',           -- Enqueued, awaiting worker pickup
            'in_progress',       -- Picked up by specialized device agent
            'pending_approval',  -- Intercepted at SAFEHOOD Human Approval Gate
            'approved',          -- Human sign-off granted; unlocks downstream fan-out
            'rejected',          -- Sign-off denied; execution halted or routed to edit
            'completed',         -- Task finished; output artifacts dropped to state store
            'failed'             -- Worker exception or confidence gate failure
        );
    END IF;

    IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'topology_type_enum') THEN
        CREATE TYPE topology_type_enum AS ENUM (
            'sequential_chain',  -- Step-by-step logic (Output A -> Input B)
            'gate_fan_out',     -- Single trigger -> Approval Gate -> N parallel actions
            'mixdown'            -- Multi-input synthesis into composite output
        );
    END IF;
END $$;

-- 3. Initialize PGMQ Queues (Wake-Mux Track Mapping & Reserved Expansion Slots)
SELECT pgmq.create('pgmq_track_00_memex');     -- Memex / SQLite & Vector Retrieval
SELECT pgmq.create('pgmq_track_01_kernel');    -- Kernel Liveness & Hardware Tolerances
SELECT pgmq.create('pgmq_track_02_shem');      -- Shem Logic, Regex Soldering & WCAG A11Y
SELECT pgmq.create('pgmq_track_03_synth');     -- Local LLM Synthesis & OpenSCAD CAD
SELECT pgmq.create('pgmq_dlq');                -- Dead Letter Queue (poison pills & contract failures)

-- Reserved Hopper Expansion Queues
SELECT pgmq.create('pgmq_expansion_sensor_mesh');        -- Remote Edge Environmental Sensor Mesh
SELECT pgmq.create('pgmq_expansion_node_handshake');     -- pap:// Peer-to-Peer Consortium Handshake
SELECT pgmq.create('pgmq_expansion_actuator_dispatch');  -- Outbound Gate 2 Physical Actuator Dispatch

-- 4. Central Artifacts State Store Table
CREATE TABLE IF NOT EXISTS artifacts (
    artifact_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    session_id UUID,
    task_id UUID,
    aggregate_id UUID,
    artifact_type VARCHAR(64) NOT NULL,                   -- e.g. 'cad_stub', 'stl_mesh', 'wcag_alt_text', 'captains_log'
    content_payload JSONB NOT NULL DEFAULT '{}'::jsonb,   -- Core payload data or local URI storage pointer
    source_origin VARCHAR(128) NOT NULL,                  -- Worker node, agent ID, or human creator
    cryptographic_hash VARCHAR(64),                        -- sha256 payload digest
    provenance_metadata JSONB DEFAULT '{}'::jsonb,        -- Confidence scores, model_version, execution_time_ms
    parent_artifact_ids UUID[] DEFAULT '{}',              -- Graph lineage pointers (has_parent, is_section_of)
    permissions JSONB DEFAULT '{"access": "sovereign_local"}'::jsonb,
    created_at TIMESTAMPTZ DEFAULT clock_timestamp() NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_artifacts_session ON artifacts (session_id);
CREATE INDEX IF NOT EXISTS idx_artifacts_type ON artifacts (artifact_type);
CREATE INDEX IF NOT EXISTS idx_artifacts_lineage ON artifacts USING GIN (parent_artifact_ids);

-- 5. Tasks Queue & State Machine Table (Common Mutation Contract Enforcer)
CREATE TABLE IF NOT EXISTS tasks (
    task_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    session_id UUID NOT NULL,
    queue_name VARCHAR(64) NOT NULL,                      -- e.g. 'pgmq_track_02_shem', 'kinetic_gcode_dispatch'
    topology_type topology_type_enum NOT NULL,
    status task_status_enum DEFAULT 'pending' NOT NULL,

    -- Common Mutation Contract Outer Fields
    schema_revision INT NOT NULL DEFAULT 1,
    request_id UUID NOT NULL DEFAULT gen_random_uuid(),
    operation VARCHAR(128) NOT NULL,                       -- e.g. /projects/{id}/atus/publish, /offers/{id}/claim
    project_id UUID NOT NULL,                              -- Bound project enclave / processing domain
    aggregate_id UUID NOT NULL UNIQUE,                     -- Opaque ID of target entity (atu_id, assignment_id)
    expected_revision INT NOT NULL DEFAULT 0,              -- Optimistic concurrency control (CAS)
    revision INT NOT NULL DEFAULT 0,                       -- Current optimistic-lock revision counter
    idempotency_key VARCHAR(64) NOT NULL UNIQUE,           -- Scoped deduplication key (min 16 chars)
    actor_ref VARCHAR(128) NOT NULL,                       -- Authenticated identity reference
    purpose VARCHAR(128) NOT NULL,                         -- Operational purpose declaration
    authority_epoch INT NOT NULL DEFAULT 0,                -- Grants exclusive assignment authority epoch
    policy_digest VARCHAR(71) NOT NULL,                    -- sha256 PolicyBundle hash (^sha256:[a-f0-9]{64}$)

    -- Payload & Artifact Links
    input_artifact_ids UUID[] DEFAULT '{}',
    output_artifact_ids UUID[] DEFAULT '{}',
    payload JSONB NOT NULL DEFAULT '{}'::jsonb,            -- Strict operational payload

    -- Execution Telemetry & Gate Metadata
    worker_id VARCHAR(128),
    attempt_count INT DEFAULT 0 NOT NULL,
    max_retries INT DEFAULT 3 NOT NULL,
    approval_metadata JSONB DEFAULT '{}'::jsonb,           -- Operator ID, microsecond timestamp, notes

    created_at TIMESTAMPTZ DEFAULT clock_timestamp() NOT NULL,
    updated_at TIMESTAMPTZ DEFAULT clock_timestamp() NOT NULL,
    completed_at TIMESTAMPTZ
);

CREATE INDEX IF NOT EXISTS idx_tasks_queue_status ON tasks (queue_name, status) WHERE status = 'pending';
CREATE INDEX IF NOT EXISTS idx_tasks_session_id ON tasks (session_id);
CREATE INDEX IF NOT EXISTS idx_tasks_idempotency ON tasks (idempotency_key);
CREATE INDEX IF NOT EXISTS idx_tasks_project_aggregate ON tasks (project_id, aggregate_id);

-- 6. Trigger Mechanics: Human Approval Gate Parallel Fan-Out
CREATE OR REPLACE FUNCTION trigger_human_approval_fanout()
RETURNS TRIGGER AS $$
BEGIN
    -- Detect state shift to 'approved' at SAFEHOOD Human Approval Gate
    IF OLD.status = 'pending_approval' AND NEW.status = 'approved' THEN

        -- Lane A: Unlock downstream physical hardware dispatch
        INSERT INTO tasks (
            session_id, queue_name, topology_type, status,
            operation, project_id, aggregate_id, idempotency_key,
            actor_ref, purpose, authority_epoch, policy_digest,
            input_artifact_ids, payload
        ) VALUES (
            NEW.session_id, 'pgmq_expansion_actuator_dispatch', 'gate_fan_out', 'pending',
            '/actuators/dispatch', NEW.project_id, uuid_generate_v5(NEW.task_id, 'actuator'), md5(NEW.task_id::text || '_actuator'),
            NEW.actor_ref, 'physical_actuator_dispatch', NEW.authority_epoch, NEW.policy_digest,
            NEW.input_artifact_ids, jsonb_build_object('action', 'dispatch_to_actuators', 'approved_by', NEW.approval_metadata->>'operator_id')
        );

        -- Lane B: Unlock parallel documentation & spec sheet compilation
        INSERT INTO tasks (
            session_id, queue_name, topology_type, status,
            operation, project_id, aggregate_id, idempotency_key,
            actor_ref, purpose, authority_epoch, policy_digest,
            input_artifact_ids, payload
        ) VALUES (
            NEW.session_id, 'pgmq_track_02_shem', 'gate_fan_out', 'pending',
            '/docs/compile_spec', NEW.project_id, uuid_generate_v5(NEW.task_id, 'spec'), md5(NEW.task_id::text || '_spec'),
            NEW.actor_ref, 'spec_sheet_compilation', NEW.authority_epoch, NEW.policy_digest,
            NEW.input_artifact_ids, jsonb_build_object('action', 'compile_spec_pdf', 'approved_by', NEW.approval_metadata->>'operator_id')
        );

        -- Lane C: Append microsecond transaction telemetry to Immutable Forensic Ledger
        INSERT INTO artifacts (
            session_id, artifact_type, content_payload, source_origin, cryptographic_hash, provenance_metadata
        ) VALUES (
            NEW.session_id,
            'captains_log_entry',
            jsonb_build_object(
                'event', 'HUMAN_GATE_APPROVAL_GRANTED',
                'task_id', NEW.task_id,
                'operator', NEW.approval_metadata->>'operator_id',
                'timestamp', clock_timestamp()
            ),
            'SAFEHOOD_APPROVAL_GATE',
            encode(digest(clock_timestamp()::text, 'sha256'), 'hex'),
            jsonb_build_object('ledger_target', 'captains_log_index.json')
        );

    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS on_task_approved ON tasks;
CREATE TRIGGER on_task_approved
    AFTER UPDATE ON tasks
    FOR EACH ROW
    EXECUTE FUNCTION trigger_human_approval_fanout();
