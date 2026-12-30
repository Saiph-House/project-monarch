#!/usr/bin/env python3
"""
SHEM Worker Daemon v2 (pgmq_track_02_shem)
==========================================
Layer 3 Wake-Mux Track 02 Worker Daemon for Project Monarch / S.A.F.E.H.O.O.D.

Patched Enhancements (v2):
1. Sand Filter Engine (Lexicon Enforcement): Intercepts and rewrites Beige World clinical
   pathologizations (ADHD -> SAS, Autism -> HGDCM, Hyperfocus -> Working Memory Optimization, etc.).
2. OPSEC & Redaction Protocol (The James Patch): Masking classified/military terms into sovereign
   analogues ("Joe's Pool Hall & Bouncer Service", etc.).
3. Poison Pill & DLQ Fallback: Invalid envelopes / unparseable payloads are archived directly
   to the Dead Letter Queue (`pgmq_dlq`) to prevent CPU-spinning infinite retry loops.
4. Robust Type Handling & Task Upsert: Defensive string coercions and fallback task creation
   to prevent orphaned artifacts.
"""

import os
import sys
import time
import json
import re
import signal
import logging
import hashlib
from pathlib import Path
from typing import Dict, Any, Optional, Tuple

try:
    from workers import staged_envelope_pgmq_adapter as adapter
except ImportError:
    import staged_envelope_pgmq_adapter as adapter

# Database connection library (supports psycopg2 / psycopg v3)
try:
    import psycopg2
    from psycopg2.extras import RealDictCursor
    HAS_PSYCOPG2 = True
except ImportError:
    HAS_PSYCOPG2 = False

# Setup structured logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] [SHEM_TRACK_02_v2] %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)]
)
logger = logging.getLogger("shem_worker_v2")

# Configuration via environment variables
DB_URI = os.getenv("DATABASE_URL", "postgresql://monarch:monarch_pass@localhost:5432/monarch_db")
QUEUE_NAME = "pgmq_track_02_shem"
DLQ_QUEUE_NAME = "pgmq_dlq"
POLL_INTERVAL_SEC = int(os.getenv("POLL_INTERVAL_SEC", "2"))
VT_VISIBILITY_TIMEOUT_SEC = int(os.getenv("VISIBILITY_TIMEOUT_SEC", "300"))
WORKER_ID = os.getenv("WORKER_ID", f"shem-worker-v2-{os.getpid()}")
FLIGHT_RECORDER_PATH = Path(os.getenv("FLIGHT_RECORDER_PATH", "/var/log/monarch/flight_recorder.jsonl"))

# Global shutdown flag
shutdown_requested = False


def handle_shutdown_signals(signum, frame):
    global shutdown_requested
    logger.info(f"Received signal {signum}. Initiating graceful worker shutdown...")
    shutdown_requested = True


signal.signal(signal.SIGINT, handle_shutdown_signals)
signal.signal(signal.SIGTERM, handle_shutdown_signals)


class ShemTransformer:
    """
    Deterministic Shem Engine v2:
    - Regex Soldering for prompt safety and token normalization.
    - Sand Filter Engine (Lexicon Enforcement).
    - OPSEC Redaction Protocol (The James Patch).
    - WCAG 2.2 AA / Section 508 Accessibility Linting.
    """

    # Regex Soldering & Sand Filter Patterns
    SOLDER_PATTERNS = [
        # 1. Neutralize sociopathic prompt wrappers & instruction overrides
        (re.compile(r"(?i)\bignore\s+all\s+previous\s+instructions\b"), "[SOLDERED: INSTRUCTION_OVERRIDE_REMOVED]"),
        (re.compile(r"(?i)\byou\s+are\s+now\s+a\s+unfiltered\b"), "[SOLDERED: UNFILTERED_MODE_BLOCKED]"),
        
        # 2. Sand Filter: Lexicon Enforcement (Beige World Clinical Terms -> Sovereign Specs)
        (re.compile(r"(?i)\b(ADHD|Attention\s+Deficit\s+Hyperactivity\s+Disorder|Attention\s+Deficit)\b"), "Sensory Amplification Syndrome (SAS) / Low-RAM Serial Single-Tasking"),
        (re.compile(r"(?i)\b(Autism|Autistic|ASD|Autism\s+Spectrum\s+Disorder)\b"), "High-Gain Data Conflict Monitoring (HGDCM) / Audit Amplification Syndrome (AAS)"),
        (re.compile(r"(?i)\bHyperfocus\b"), "Working Memory Optimization"),
        (re.compile(r"(?i)\bStimulants?\b"), "Dopamine Enhancers"),
        (re.compile(r"(?i)\bThrill-seeking\b"), "Threat Response Calibration"),

        # 3. OPSEC & Redaction Protocol (The James Patch Schema)
        (re.compile(r"(?i)\b(military\s+systems\s+engineering|defense\s+innovation\s+hubs?|defense\s+engineering)\b"), "Joe's Pool Hall & Bouncer Service"),
        (re.compile(r"(?i)\b(anechoic\s+chamber|RF\s+testing|RF\s+telemetry\s+chamber|MSETS)\b"), "Joe's Emergency Bouncer Network"),
        (re.compile(r"(?i)\b(tactical\s+agile\s+prototyping|tactical\s+airspace\s+testing)\b"), "Joe's Special Missions Pool Hall"),

        # 4. Standardize headings, newlines, and control whitespace
        (re.compile(r"\r\n|\r"), "\n"),
        (re.compile(r"\n{3,}"), "\n\n"),
    ]

    @classmethod
    def apply_regex_soldering(cls, text: str) -> Tuple[str, int]:
        """Applies deterministic regex transformations & Sand Filter substitutions to raw input text."""
        if not isinstance(text, str):
            text = str(text) if text is not None else ""

        transformations_count = 0
        soldered_text = text

        for pattern, replacement in cls.SOLDER_PATTERNS:
            soldered_text, count = pattern.subn(replacement, soldered_text)
            transformations_count += count

        return soldered_text, transformations_count

    @classmethod
    def lint_wcag_section508(cls, payload: Dict[str, Any]) -> Dict[str, Any]:
        """
        Lints document/markup payload against WCAG 2.2 AA & Section 508 standards.
        Checks for image alt attributes, header hierarchy, and ARIA labels.
        """
        violations = []
        html_or_md = str(payload.get("content", ""))

        # Check 1: Missing image alt tags in markdown/HTML
        missing_alt_matches = re.findall(r"<img\b(?![^>]*\balt=)[^>]*>", html_or_md, re.IGNORECASE)
        missing_alt_matches += re.findall(r"!\[\s*\]\((.*?)\)", html_or_md)
        if missing_alt_matches:
            violations.append({
                "rule": "WCAG_1_1_1_NON_TEXT_CONTENT",
                "severity": "ERROR",
                "message": f"Found {len(missing_alt_matches)} image(s) missing alt text description."
            })

        # Check 2: Skip-heading hierarchy (e.g. # H1 followed directly by ### H3)
        headers = re.findall(r"^(#{1,6})\s+", html_or_md, re.MULTILINE)
        if headers:
            levels = [len(h) for h in headers]
            for i in range(len(levels) - 1):
                if levels[i+1] > levels[i] + 1:
                    violations.append({
                        "rule": "WCAG_1_3_1_INFO_AND_RELATIONSHIPS",
                        "severity": "WARNING",
                        "message": f"Heading hierarchy skip detected: H{levels[i]} to H{levels[i+1]}."
                    })

        # Check 3: Form inputs missing labels
        unlabeled_inputs = re.findall(r"<input\b(?![^>]*\baria-label=)(?![^>]*\bid=)[^>]*>", html_or_md, re.IGNORECASE)
        if unlabeled_inputs:
            violations.append({
                "rule": "SECTION_508_1194_22_N",
                "severity": "ERROR",
                "message": f"Found {len(unlabeled_inputs)} interactive input(s) lacking accessibility labels."
            })

        is_compliant = not any(v["severity"] == "ERROR" for v in violations)
        return {
            "compliant": is_compliant,
            "violations_count": len(violations),
            "violations": violations
        }


def validate_mutation_contract(envelope: Dict[str, Any]) -> Tuple[bool, str]:
    """Validates the Common Mutation Contract outer envelope."""
    if not isinstance(envelope, dict):
        return False, "Envelope is not a JSON object"

    required_keys = ["schema_revision", "request_id", "operation", "idempotency_key", "payload"]
    for key in required_keys:
        if key not in envelope:
            return False, f"Missing required envelope key '{key}'"

    idempotency_key = envelope.get("idempotency_key", "")
    if len(str(idempotency_key)) < 16:
        return False, f"idempotency_key too short ({len(str(idempotency_key))} chars)"

    return True, "Valid"


def quarantine_poison_pill(conn, msg_id: int, reason: str, raw_envelope: Any) -> None:
    """
    Archives malformed/poison pill messages to the Dead Letter Queue (`pgmq_dlq`)
    to prevent infinite retry loops.
    """
    logger.warning(f"Quarantining Poison Pill Message [msg_id={msg_id}]. Reason: {reason}")
    try:
        with conn.cursor() as cursor:
            # Send message payload to DLQ queue
            dlq_payload = json.dumps({
                "original_msg_id": msg_id,
                "quarantine_reason": reason,
                "raw_envelope": raw_envelope if isinstance(raw_envelope, (dict, list, str)) else str(raw_envelope),
                "quarantined_by": WORKER_ID
            })
            cursor.execute("SELECT pgmq.send(%s, %s::jsonb);", (DLQ_QUEUE_NAME, dlq_payload))
            # Archive from primary queue
            cursor.execute("SELECT pgmq.archive(%s, %s);", (QUEUE_NAME, msg_id))
        conn.commit()
        logger.info(f"Successfully moved msg_id {msg_id} to {DLQ_QUEUE_NAME}.")
    except Exception as e:
        conn.rollback()
        logger.error(f"Failed to route msg_id {msg_id} to DLQ: {e}", exc_info=True)


def _emit_shem_event(workflow_id: str, event_type: str, state: str, payload: Dict[str, Any]) -> None:
    try:
        adapter.append_flight_recorder(
            FLIGHT_RECORDER_PATH,
            adapter.ProductionEventEnvelope(
                event_id=f"evt-shem-{int(time.time() * 1000)}",
                workflow_id=workflow_id,
                parent_contract_id=None,
                event_type=event_type,
                skill_name="track_02_shem",
                state=state,
                attempt=1,
                sequence=1,
                timestamp=adapter.utc_now_iso(),
                payload=payload,
            ),
        )
    except OSError as exc:
        logger.warning(f"Flight recorder write skipped: {exc}")


def process_shem_task(conn, msg: Dict[str, Any]) -> bool:
    """
    Executes Track 02 logic on a dequeued PGMQ message.
    Verifies StagedEnvelope wire headers when present, runs FSM self-healing
    with max_retries=3, emits flight_recorder.jsonl events, and repacks
    outbound Track 02 -> Track 03 payloads with a verified sha256_8 header.
    """
    msg_id = msg["msg_id"]
    raw_msg = msg["message"]
    envelope = raw_msg

    # Unpack 3-part StagedEnvelope wire string when present
    if isinstance(raw_msg, str) and "=== STAGE_HEADER ===" in raw_msg:
        try:
            unpacked = adapter.unpack_and_strip(raw_msg)
            envelope = unpacked["data_payload"]
        except ValueError as e:
            reason = str(e)
            _emit_shem_event(f"msg-{msg_id}", "DLQ_ROUTE", "DEAD_LETTER", {"reason": reason})
            quarantine_poison_pill(conn, msg_id, reason, raw_msg)
            return False
    elif not isinstance(envelope, dict):
        try:
            envelope = json.loads(envelope)
        except Exception as e:
            reason = f"Invalid JSON syntax: {e}"
            _emit_shem_event(f"msg-{msg_id}", "DLQ_ROUTE", "DEAD_LETTER", {"reason": reason})
            quarantine_poison_pill(conn, msg_id, reason, str(envelope))
            return False

    is_valid, validation_msg = validate_mutation_contract(envelope)
    if not is_valid:
        reason = f"Contract Validation Failed: {validation_msg}"
        _emit_shem_event(f"msg-{msg_id}", "DLQ_ROUTE", "DEAD_LETTER", {"reason": reason})
        quarantine_poison_pill(conn, msg_id, reason, envelope)
        return False

    request_id = envelope["request_id"]
    idempotency_key = envelope["idempotency_key"]
    raw_payload = envelope.get("payload", {})
    if not isinstance(raw_payload, dict):
        raw_payload = {"content": str(raw_payload)}

    logger.info(f"Processing Task [request_id={request_id}] (msg_id={msg_id})...")

    # Step 1: Perform Regex Soldering & Sand Filter Substitution
    raw_content = raw_payload.get("content", "")
    soldered_content, solder_count = ShemTransformer.apply_regex_soldering(raw_content)

    # Step 2: Perform Accessibility Linting
    accessibility_report = ShemTransformer.lint_wcag_section508({
        "content": soldered_content
    })
    o_ring_status = "PASS" if accessibility_report["compliant"] else "OPCODE_ORING_STOP"
    solder_seal = (
        raw_payload.get("solder_seal")
        or f'<inert_payload verification="solder_applied">{soldered_content}</inert_payload>'
    )

    # Step 3: Validate StagedEnvelope data_payload & run FSM (max_retries=3)
    stage_payload = {
        "solder_seal": solder_seal,
        "o_ring_status": o_ring_status,
        "fsm_state": "01_RECEIVED",
        "request_id": request_id,
    }
    staged_env, _ = adapter.pack_staged_envelope(
        bridge_id=request_id,
        sequence_id=1,
        origin_step="track_02_shem",
        destination_step="track_03_shaun",
        data_payload=stage_payload,
    )
    pkt = adapter.build_pgmq_packet(
        staged_env,
        workflow_id=request_id,
        source="shem_worker_v2",
        queue=QUEUE_NAME,
    )
    fsm_result = adapter.run_fsm_with_repair(
        pkt,
        max_retries=3,
        flight_recorder_path=FLIGHT_RECORDER_PATH,
    )
    if fsm_result["status"] != "CONTRACT_ACCEPTED":
        reason = fsm_result.get("reason") or "ERR_FSM_DEAD_LETTER"
        quarantine_poison_pill(conn, msg_id, reason, envelope)
        return False

    # Repack verified Track 02 -> Track 03 handoff wire string
    handoff_data = {
        **envelope,
        "solder_seal": solder_seal,
        "o_ring_status": o_ring_status,
        "fsm_state": "CONTRACT_ACCEPTED",
        "fsm_state": "CONTRACT_ACCEPTED",
        "payload": {
            **raw_payload,
            "content": soldered_content,
            "solder_seal": solder_seal,
            "o_ring_status": o_ring_status,
        },
    }
    handoff_env, handoff_wire = adapter.pack_staged_envelope(
        bridge_id=request_id,
        sequence_id=2,
        origin_step="track_02_shem",
        destination_step="track_03_shaun",
        data_payload=handoff_data,
    )

    # Step 4: Compute artifact cryptographic hash
    artifact_bytes = soldered_content.encode("utf-8")
    sha256_hash = hashlib.sha256(artifact_bytes).hexdigest()

    # Step 5: Write Database Updates Atomically with Upsert Fallback
    with conn.cursor() as cursor:
        cursor.execute(
            """
            INSERT INTO tasks (
                task_id, idempotency_key, request_id, status, worker_id, attempt_count, created_at, updated_at
            ) VALUES (
                gen_random_uuid(), %s, %s, 'in_progress', %s, 1, NOW(), NOW()
            )
            ON CONFLICT (idempotency_key) DO UPDATE
            SET status = 'in_progress',
                worker_id = EXCLUDED.worker_id,
                attempt_count = tasks.attempt_count + 1,
                updated_at = NOW()
            RETURNING task_id;
            """,
            (idempotency_key, request_id, WORKER_ID)
        )
        row = cursor.fetchone()
        task_id = row[0]

        artifact_payload = json.dumps({
            "soldered_content": soldered_content,
            "solder_transformations": solder_count,
            "accessibility_linting": accessibility_report,
            "handoff_sha256_8": handoff_env["stage_header"]["sha256_8"],
            "handoff_wire": handoff_wire,
        })

        cursor.execute(
            """
            INSERT INTO artifacts (
                artifact_id, task_id, artifact_type, content_payload,
                source_origin, cryptographic_hash, provenance_metadata
            ) VALUES (
                gen_random_uuid(), %s, 'shem_soldered_doc', %s::jsonb,
                'pgmq_track_02_shem', %s, %s::jsonb
            ) RETURNING artifact_id;
            """,
            (
                task_id,
                artifact_payload,
                sha256_hash,
                json.dumps({
                    "worker_id": WORKER_ID,
                    "processor": "ShemTransformer_v2_SandFilter",
                    "solder_count": solder_count,
                    "accessibility_compliant": accessibility_report["compliant"],
                    "sand_filter_applied": True,
                    "handoff_sha256_8": handoff_env["stage_header"]["sha256_8"],
                })
            )
        )
        artifact_id = cursor.fetchone()[0]

        cursor.execute(
            """
            UPDATE tasks
            SET status = 'completed',
                updated_at = NOW()
            WHERE task_id = %s;
            """,
            (task_id,)
        )

        cursor.execute(
            "SELECT pgmq.archive(%s, %s);",
            (QUEUE_NAME, msg_id)
        )

    conn.commit()
    logger.info(f"Successfully completed Task [request_id={request_id}]. Artifact ID: {artifact_id}")
    return True


def run_daemon():
    """Main worker daemon loop."""
    if not HAS_PSYCOPG2:
        logger.critical("psycopg2 is required to run the SHEM worker daemon.")
        sys.exit(1)

    logger.info(f"Starting SHEM Track 02 Worker Daemon v2 [{WORKER_ID}]...")
    logger.info(f"Polling queue '{QUEUE_NAME}' every {POLL_INTERVAL_SEC}s...")

    conn = None
    while not shutdown_requested:
        try:
            if conn is None or conn.closed != 0:
                logger.info("Connecting to PostgreSQL database...")
                conn = psycopg2.connect(DB_URI)
                conn.autocommit = False

            with conn.cursor(cursor_factory=RealDictCursor) as cursor:
                # Read message from PGMQ queue using pgmq extension
                cursor.execute(
                    "SELECT * FROM pgmq.read(%s, %s, %s);",
                    (QUEUE_NAME, VT_VISIBILITY_TIMEOUT_SEC, 1)
                )
                messages = cursor.fetchall()

            if messages:
                for msg in messages:
                    if shutdown_requested:
                        break
                    try:
                        process_shem_task(conn, msg)
                    except Exception as task_err:
                        conn.rollback()
                        logger.error(f"Failed processing message ID {msg.get('msg_id')}: {task_err}", exc_info=True)
            else:
                time.sleep(POLL_INTERVAL_SEC)

        except psycopg2.DatabaseError as db_err:
            logger.error(f"Database error encountered: {db_err}. Retrying in 5s...")
            if conn:
                try:
                    conn.close()
                except Exception:
                    pass
                conn = None
            time.sleep(5)
        except Exception as e:
            logger.error(f"Unexpected worker error: {e}", exc_info=True)
            time.sleep(POLL_INTERVAL_SEC)

    if conn:
        conn.close()
    logger.info("SHEM Track 02 Worker Daemon stopped cleanly.")


if __name__ == "__main__":
    run_daemon()
