-- =============================================================================
-- PROJECT MONARCH: SQL UNIT TEST SUITE
-- Component: Trigger Verification for monarch_security.prevent_return_penalization
-- Enforces: INV-08 (Non-Penalization & Stray Sanctuary Law Protection)
-- =============================================================================

BEGIN;

-- 1. SETUP TEST ENVIRONMENT & TEMPORARY IDENTIFIERS
DO $$
DECLARE
    v_test_worker_id UUID := gen_random_uuid();
    v_test_assignment_1 UUID := gen_random_uuid();
    v_test_assignment_2 UUID := gen_random_uuid();
    v_test_task_id UUID := gen_random_uuid();
    v_test_session_id UUID := gen_random_uuid();
    
    v_count INT;
    v_protected_returns INT;
    v_timestamp_before TIMESTAMPTZ;
    v_timestamp_after TIMESTAMPTZ;
BEGIN
    RAISE NOTICE '=================================================================';
    RAISE NOTICE 'STARTING TRIGGER TEST: trg_protect_worker_on_return';
    RAISE NOTICE 'Test Worker ID: %', v_test_worker_id;
    RAISE NOTICE '=================================================================';

    -- -------------------------------------------------------------------------
    -- TEST 1: VERIFY NO REPUTATION SHIELD RECORD EXISTS INITIALLY
    -- -------------------------------------------------------------------------
    SELECT COUNT(*) INTO v_count 
    FROM monarch_security.worker_reputation_shield 
    WHERE worker_id = v_test_worker_id;

    IF v_count <> 0 THEN
        RAISE EXCEPTION 'TEST 1 FAILED: Worker reputation shield already exists prior to event insertion.';
    END IF;
    RAISE NOTICE '[TEST 1 PASSED] Initial state verified: No shield record exists for worker.';

    -- -------------------------------------------------------------------------
    -- TEST 2: INSERT FIRST RETURN-TO-HUB EVENT & VERIFY INITIAL SHIELD CREATION
    -- -------------------------------------------------------------------------
    INSERT INTO monarch_security.return_to_hub_events (
        assignment_id,
        task_id,
        worker_id,
        operational_category,
        observed_locally,
        session_id,
        assignment_revision
    ) VALUES (
        v_test_assignment_1,
        v_test_task_id,
        v_test_worker_id,
        'worker_requested',
        TRUE,
        v_test_session_id,
        1
    );

    -- Check that row was created with protected_returns_count = 1
    SELECT protected_returns_count, last_audit_timestamp 
    INTO v_protected_returns, v_timestamp_before
    FROM monarch_security.worker_reputation_shield 
    WHERE worker_id = v_test_worker_id;

    IF v_protected_returns IS NULL OR v_protected_returns <> 1 THEN
        RAISE EXCEPTION 'TEST 2 FAILED: Expected protected_returns_count = 1, found %', v_protected_returns;
    END IF;
    RAISE NOTICE '[TEST 2 PASSED] First Return-to-Hub event inserted. Shield created with protected_returns_count = 1.';

    -- Small delay to guarantee timestamp difference for Test 3
    PERFORM pg_sleep(0.01);

    -- -------------------------------------------------------------------------
    -- TEST 3: INSERT SECOND RETURN-TO-HUB EVENT & VERIFY INCREMENT (UPSERT)
    -- -------------------------------------------------------------------------
    INSERT INTO monarch_security.return_to_hub_events (
        assignment_id,
        task_id,
        worker_id,
        operational_category,
        observed_locally,
        session_id,
        assignment_revision
    ) VALUES (
        v_test_assignment_2,
        v_test_task_id,
        v_test_worker_id,
        'environment_mismatch',
        TRUE,
        v_test_session_id,
        2
    );

    SELECT protected_returns_count, last_audit_timestamp 
    INTO v_protected_returns, v_timestamp_after
    FROM monarch_security.worker_reputation_shield 
    WHERE worker_id = v_test_worker_id;

    IF v_protected_returns <> 2 THEN
        RAISE EXCEPTION 'TEST 3 FAILED: Expected protected_returns_count = 2, found %', v_protected_returns;
    END IF;

    IF v_timestamp_after <= v_timestamp_before THEN
        RAISE EXCEPTION 'TEST 3 FAILED: expected last_audit_timestamp to update. Before: %, After: %', 
            v_timestamp_before, v_timestamp_after;
    END IF;

    RAISE NOTICE '[TEST 3 PASSED] Second Return-to-Hub event inserted. Counter successfully incremented to 2 and timestamp updated.';

    RAISE NOTICE '=================================================================';
    RAISE NOTICE 'ALL TRIGGER VERIFICATION TESTS PASSED SUCCESSFULLY!';
    RAISE NOTICE '=================================================================';
END $$;

-- Rollback transaction to maintain database cleanliness
ROLLBACK;
