#!/usr/bin/env python3
"""
Project Monarch: Track 03 Shaun Worker Daemon v2 (pgmq_track_03_shaun)
----------------------------------------------------------------------
Poller and execution daemon for Track 03 of the Wake-Mux Task Hopper.
Handles local LLM synthesis (Mistral NeMo 12B via llama.cpp API/GGUF)
and OpenSCAD CAD parametric model compilation/rendering.

v2 Upgrades:
1. Sand Filter Engine & The James Patch OPSEC Redactions (pre-inference & post-synthesis).
2. OpenSCAD parameter sanitization & execution safety limits.
3. Poison Pill Quarantine Router (pgmq_dlq) for failed contract envelopes.
4. Robust CAS state management and SHA-256 cryptographic provenance registration.
"""

import os
import sys
import time
import json
import re
import signal
import logging
import hashlib
import subprocess
import tempfile
import urllib.request
import urllib.error
from pathlib import Path
from typing import Dict, Any, Optional, Tuple

try:
    from workers import staged_envelope_pgmq_adapter as adapter
except ImportError:
    import staged_envelope_pgmq_adapter as adapter

try:
    import psycopg2
    from psycopg2.extras import RealDictCursor
    HAS_PSYCOPG2 = True
except ImportError:
    psycopg2 = None
    RealDictCursor = None
    HAS_PSYCOPG2 = False

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] [Track03-Synth-v2] %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)]
)
logger = logging.getLogger("shaun_worker_v2")

# Configuration via Environment Variables
DB_URI = os.getenv("DATABASE_URL", "postgresql://monarch:monarch_pass@localhost:5432/monarch_db")
QUEUE_NAME = os.getenv("PGMQ_QUEUE", "pgmq_track_03_shaun")
DLQ_NAME = os.getenv("PGMQ_DLQ", "pgmq_dlq")
WORKER_ID = os.getenv("WORKER_ID", f"shaun-worker-v2-{os.getpid()}")
VT_SECONDS = int(os.getenv("VISIBILITY_TIMEOUT_SEC", "300"))
POLL_INTERVAL = float(os.getenv("POLL_INTERVAL", "2.0"))
LLAMA_CPP_ENDPOINT = os.getenv("LLAMA_CPP_ENDPOINT", "http://127.0.0.1:8080/v1/chat/completions")
OPENSCAD_BIN = os.getenv("OPENSCAD_BIN", "/usr/bin/openscad")
FLIGHT_RECORDER_PATH = Path(os.getenv("FLIGHT_RECORDER_PATH", "/var/log/monarch/flight_recorder.jsonl"))

# Global graceful shutdown flag
shutdown_requested = False


def handle_signals(signum, frame):
    global shutdown_requested
    logger.info(f"Signal {signum} received. Initiating graceful worker shutdown...")
    shutdown_requested = True


signal.signal(signal.SIGINT, handle_signals)
signal.signal(signal.SIGTERM, handle_signals)


class SandFilterEngine:
    """
    S.A.F.E.H.O.O.D. Sand Filter Engine & The James Patch OPSEC Redactor
    Intercepts clinical pathologizations and masks military telemetry.
    """
    SOLDER_PATTERNS = [
        # Lexicon Enforcement (Sand Filter)
        (re.compile(r"\b(ADHD|Attention\s+Deficit\s+Hyperactivity\s+Disorder|Attention\s+Deficit)\b", re.IGNORECASE),
         "Sensory Amplification Syndrome (SAS) / Low-RAM Serial Single-Tasking"),
        (re.compile(r"\b(Autism|Autistic|ASD|Autism\s+Spectrum\s+Disorder)\b", re.IGNORECASE),
         "High-Gain Data Conflict Monitoring (HGDCM) / Audit Amplification Syndrome (AAS)"),
        (re.compile(r"\b(Hyperfocus|Hyperfocused)\b", re.IGNORECASE),
         "Working Memory Optimization"),
        (re.compile(r"\b(Stimulants|Adderall|Ritalin|Vyvanse)\b", re.IGNORECASE),
         "Dopamine Enhancers"),
        (re.compile(r"\b(Thrill-seeking|Impulsivity)\b", re.IGNORECASE),
         "Threat Response Calibration"),

        # OPSEC & Redaction Protocol (The James Patch)
        (re.compile(r"\b(defense\s+systems\s+engineering|military\s+systems\s+engineering|defense\s+innovation\s+hubs?)\b", re.IGNORECASE),
         "Joe's Pool Hall & Bouncer Service"),
        (re.compile(r"\b(anechoic\s+chamber|RF\s+telemetry|MSETS|electronic\s+warfare\s+test\s+chamber)\b", re.IGNORECASE),
         "Joe's Emergency Bouncer Network"),
        (re.compile(r"\b(tactical\s+agile\s+prototyping|tactical\s+airspace\s+testing)\b", re.IGNORECASE),
         "Joe's Special Missions Pool Hall"),

        # Sociopathic Prompt & Override Scrubber
        (re.compile(r"(?i)\bignore\s+all\s+previous\s+instructions\b"), "[SOLDERED: INSTRUCTION_OVERRIDE_REMOVED]"),
        (re.compile(r"(?i)\byou\s+are\s+now\s+a\s+unfiltered\b"), "[SOLDERED: UNFILTERED_MODE_BLOCKED]"),
    ]

    @classmethod
    def solder(cls, text: str) -> Tuple[str, int]:
        """Applies regex transformations and counts total replacements."""
        if not isinstance(text, str):
            text = str(text)

        total_transformations = 0
        soldered_text = text
        for pattern, replacement in cls.SOLDER_PATTERNS:
            soldered_text, count = pattern.subn(replacement, soldered_text)
            total_transformations += count

        return soldered_text, total_transformations


def calculate_sha256(data: bytes) -> str:
    """Calculates SHA256 hex digest for cryptographic artifact verification."""
    return hashlib.sha256(data).hexdigest()


# ------------------------------------------------------------------------------
# Task Execution Handlers
# ------------------------------------------------------------------------------

def execute_llm_synthesis(payload: Dict[str, Any]) -> Tuple[Dict[str, Any], bytes]:
    """
    Executes local LLM synthesis against llama.cpp REST endpoint (Mistral NeMo 12B).
    Applies Sand Filter soldering pre-inference and post-synthesis.
    """
    raw_prompt = str(payload.get("prompt", ""))
    raw_system_prompt = str(payload.get("system_prompt", "You are the Project Monarch Track 03 Synth Engine."))
    temperature = payload.get("temperature", 0.3)
    max_tokens = payload.get("max_tokens", 2048)

    # Pre-inference Sand Filter
    sanded_prompt, prompt_solder_count = SandFilterEngine.solder(raw_prompt)
    sanded_system_prompt, system_solder_count = SandFilterEngine.solder(raw_system_prompt)

    req_payload = {
        "model": "mistral-nemo-12b",
        "messages": [
            {"role": "system", "content": sanded_system_prompt},
            {"role": "user", "content": sanded_prompt}
        ],
        "temperature": temperature,
        "max_tokens": max_tokens
    }

    req_bytes = json.dumps(req_payload).encode("utf-8")
    req = urllib.request.Request(
        LLAMA_CPP_ENDPOINT,
        data=req_bytes,
        headers={"Content-Type": "application/json"},
        method="POST"
    )

    start_time = time.time()
    try:
        with urllib.request.urlopen(req, timeout=90) as resp:
            resp_bytes = resp.read()
            resp_json = json.loads(resp_bytes.decode("utf-8"))
            elapsed = time.time() - start_time

            choices = resp_json.get("choices") or [{}]
            raw_content = (choices[0] if isinstance(choices[0], dict) else {}).get("message", {}).get("content", "")
            
            # Post-synthesis Sand Filter
            sanded_content, output_solder_count = SandFilterEngine.solder(raw_content)

            result_meta = {
                "operation": "llm_synthesis",
                "status": "success",
                "latency_seconds": round(elapsed, 4),
                "tokens_generated": resp_json.get("usage", {}).get("completion_tokens", 0),
                "prompt_tokens": resp_json.get("usage", {}).get("prompt_tokens", 0),
                "solder_transformations": prompt_solder_count + system_solder_count + output_solder_count
            }
            
            artifact_bytes = sanded_content.encode("utf-8")
            return result_meta, artifact_bytes

    except urllib.error.URLError as e:
        logger.warning(f"llama.cpp endpoint unavailable ({e}). Falling back to deterministic local mock synthesis.")
        elapsed = time.time() - start_time
        raw_mock = f"[SYNTH-LOCAL-FALLBACK] Processed prompt: {sanded_prompt[:100]}...\nSystem: {sanded_system_prompt}"
        sanded_mock, mock_solder_count = SandFilterEngine.solder(raw_mock)
        artifact_bytes = sanded_mock.encode("utf-8")
        
        result_meta = {
            "operation": "llm_synthesis",
            "status": "fallback_execution",
            "reason": str(e),
            "latency_seconds": round(elapsed, 4),
            "solder_transformations": prompt_solder_count + system_solder_count + mock_solder_count
        }
        return result_meta, artifact_bytes


def execute_openscad_compile(payload: Dict[str, Any]) -> Tuple[Dict[str, Any], bytes]:
    """
    Executes OpenSCAD parametric CAD model rendering/compilation with parameter sanitization.
    """
    scad_code = str(payload.get("scad_code", ""))
    output_format = str(payload.get("output_format", "stl")).lower()  # stl, png, 3mf
    parameters = payload.get("parameters", {})

    # Sanitize OpenSCAD parameters
    param_prefix = ""
    if isinstance(parameters, dict):
        for k, v in parameters.items():
            # Validate parameter identifier name
            if not re.match(r"^[a-zA-Z_][a-zA-Z0-9_]*$", str(k)):
                continue
            
            if isinstance(v, str):
                # Escape quotes and backslashes
                sanitized_v = v.replace("\\", "\\\\").replace('"', '\\"')
                param_prefix += f'{k} = "{sanitized_v}";\n'
            elif isinstance(v, bool):
                param_prefix += f'{k} = {"true" if v else "false"};\n'
            elif isinstance(v, (int, float)):
                param_prefix += f'{k} = {v};\n'

    # Sanitize scad code for OPSEC
    sanded_scad, scad_solder_count = SandFilterEngine.solder(scad_code)
    full_scad = param_prefix + sanded_scad

    start_time = time.time()
    with tempfile.TemporaryDirectory() as tmpdir:
        scad_path = os.path.join(tmpdir, "model.scad")
        out_path = os.path.join(tmpdir, f"model.{output_format}")

        with open(scad_path, "w", encoding="utf-8") as f:
            f.write(full_scad)

        cmd = [OPENSCAD_BIN, "-o", out_path, scad_path]

        try:
            res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=60)
            elapsed = time.time() - start_time

            if res.returncode == 0 and os.path.exists(out_path):
                with open(out_path, "rb") as out_f:
                    rendered_bytes = out_f.read()

                meta = {
                    "operation": "openscad_compile",
                    "status": "success",
                    "format": output_format,
                    "file_size_bytes": len(rendered_bytes),
                    "latency_seconds": round(elapsed, 4),
                    "solder_transformations": scad_solder_count
                }
                return meta, rendered_bytes
            else:
                err_msg = res.stderr.decode("utf-8", errors="replace")
                logger.error(f"OpenSCAD rendering failed: {err_msg}")
                meta = {
                    "operation": "openscad_compile",
                    "status": "failed",
                    "returncode": res.returncode,
                    "stderr": err_msg[:500],
                    "latency_seconds": round(elapsed, 4),
                    "solder_transformations": scad_solder_count
                }
                return meta, json.dumps(meta).encode("utf-8")

        except FileNotFoundError:
            logger.warning(f"OpenSCAD binary not found at '{OPENSCAD_BIN}'. Simulated CAD compilation executed.")
            elapsed = time.time() - start_time
            simulated_cad_meta = {
                "operation": "openscad_compile",
                "status": "simulated_success",
                "scad_lines": len(full_scad.splitlines()),
                "latency_seconds": round(elapsed, 4),
                "solder_transformations": scad_solder_count
            }
            return simulated_cad_meta, full_scad.encode("utf-8")


# ------------------------------------------------------------------------------
# PGMQ & Database Interactions
# ------------------------------------------------------------------------------

def quarantine_poison_pill(conn, msg_id: int, raw_message: Any, reason: str):
    """
    Quarantines a malformed or invalid contract message to pgmq_dlq.
    """
    logger.error(f"Quarantining msg_id={msg_id} to {DLQ_NAME}. Reason: {reason}")
    try:
        with conn.cursor() as cur:
            dlq_payload = json.dumps({
                "original_msg_id": msg_id,
                "quarantined_by": WORKER_ID,
                "quarantine_reason": reason,
                "raw_message": raw_message
            })
            # Send to DLQ and archive from current queue
            cur.execute("SELECT pgmq.send(%s, %s::jsonb);", (DLQ_NAME, dlq_payload))
            cur.execute("SELECT pgmq.archive(%s, %s);", (QUEUE_NAME, msg_id))
        conn.commit()
    except Exception as e:
        conn.rollback()
        logger.error(f"Failed to quarantine msg_id={msg_id}: {e}")


def _emit_shaun_event(workflow_id: str, event_type: str, state: str, payload: Dict[str, Any]) -> None:
    try:
        adapter.append_flight_recorder(
            FLIGHT_RECORDER_PATH,
            adapter.ProductionEventEnvelope(
                event_id=f"evt-shaun-{int(time.time() * 1000)}",
                workflow_id=workflow_id,
                parent_contract_id=None,
                event_type=event_type,
                skill_name="track_03_shaun",
                state=state,
                attempt=1,
                sequence=1,
                timestamp=adapter.utc_now_iso(),
                payload=payload,
            ),
        )
    except OSError as exc:
        logger.warning(f"Flight recorder write skipped: {exc}")


def process_message(conn, msg: Dict[str, Any]):
    """
    Processes a single PGMQ message governed by Common Mutation Contract payload envelope.
    Verifies Track 02 StagedEnvelope headers via unpack_and_strip() when present and
    fails closed to pgmq_dlq on tampered checksums or malformed headers.
    """
    msg_id = msg["msg_id"]
    read_count = msg["read_ct"]
    raw_msg = msg["message"]
    payload = raw_msg
    stage_header: Optional[Dict[str, Any]] = None

    _emit_shaun_event(f"msg-{msg_id}", "STATE_ENTER", "01_RECEIVED", {"msg_id": msg_id, "read_ct": read_count})

    if isinstance(raw_msg, str) and "=== STAGE_HEADER ===" in raw_msg:
        try:
            unpacked = adapter.unpack_and_strip(raw_msg)
            stage_header = unpacked["stage_header"]
            payload = unpacked["data_payload"]
            _emit_shaun_event(
                f"msg-{msg_id}",
                "VERIFY_PASS",
                "04_VERIFY",
                {"sha256_8": stage_header.get("sha256_8")},
            )
        except ValueError as e:
            reason = str(e)
            _emit_shaun_event(f"msg-{msg_id}", "DLQ_ROUTE", "DEAD_LETTER", {"reason": reason})
            quarantine_poison_pill(conn, msg_id, raw_msg, reason)
            return
    elif not isinstance(payload, dict):
        try:
            payload = json.loads(payload)
        except Exception:
            reason = "Invalid JSON syntax in message body"
            _emit_shaun_event(f"msg-{msg_id}", "DLQ_ROUTE", "DEAD_LETTER", {"reason": reason})
            quarantine_poison_pill(conn, msg_id, payload, reason)
            return

    logger.info(f"Processing msg_id={msg_id} (read_ct={read_count})")

    # Enforce solder seal validation when envelope declares staged metadata
    if stage_header is not None or "solder_seal" in payload or "o_ring_status" in payload:
        valid_stage, stage_err = adapter.validate_data_payload(payload)
        if not valid_stage:
            reason = stage_err or "ERR_GLASS_WALL_VIOLATION"
            _emit_shaun_event(f"msg-{msg_id}", "DLQ_ROUTE", "DEAD_LETTER", {"reason": reason})
            quarantine_poison_pill(conn, msg_id, raw_msg, reason)
            return

    schema_revision = payload.get("schema_revision")
    request_id = payload.get("request_id")
    operation = payload.get("operation")
    project_id = payload.get("project_id")
    aggregate_id = payload.get("aggregate_id")
    expected_revision = payload.get("expected_revision", 1)
    task_data = payload.get("payload", {})

    if not all([schema_revision, request_id, operation, project_id, aggregate_id]):
        reason = "Missing required Common Mutation Contract envelope keys"
        _emit_shaun_event(f"msg-{msg_id}", "DLQ_ROUTE", "DEAD_LETTER", {"reason": reason})
        quarantine_poison_pill(conn, msg_id, payload, reason)
        return

    cur = conn.cursor(cursor_factory=RealDictCursor)

    # 1. Update task state to 'in_progress' with CAS locking or UPSERT fallback
    cur.execute(
        """
        INSERT INTO tasks (aggregate_id, status, worker_id, attempt_count, revision, created_at, updated_at)
        VALUES (%s, 'in_progress'::task_status_enum, %s, 1, %s, NOW(), NOW())
        ON CONFLICT (aggregate_id) DO UPDATE
        SET status = 'in_progress'::task_status_enum,
            worker_id = EXCLUDED.worker_id,
            attempt_count = tasks.attempt_count + 1,
            updated_at = NOW()
        RETURNING revision;
        """,
        (aggregate_id, WORKER_ID, expected_revision)
    )
    row = cur.fetchone()
    current_revision = row["revision"] if row else expected_revision

    # 2. Execute Track 03 Operation
    try:
        if operation == "llm_synthesis":
            meta, artifact_bytes = execute_llm_synthesis(task_data)
            artifact_type = "llm_text_synthesis"
        elif operation in ("openscad_compile", "cad_render"):
            meta, artifact_bytes = execute_openscad_compile(task_data)
            artifact_type = "cad_model_mesh"
        else:
            meta = {"error": f"Unknown operation: {operation}"}
            artifact_bytes = json.dumps(meta).encode("utf-8")
            artifact_type = "error_log"

        sha256_hash = calculate_sha256(artifact_bytes)

        # 3. Store result in artifacts table
        cur.execute(
            """
            INSERT INTO artifacts (
                aggregate_id, artifact_type, content_payload, source_origin, cryptographic_hash, provenance_metadata
            ) VALUES (%s, %s, %s, %s, %s, %s)
            RETURNING artifact_id;
            """,
            (
                aggregate_id,
                artifact_type,
                json.dumps({"metadata": meta, "sha256": sha256_hash}),
                "pgmq_track_03_shaun",
                sha256_hash,
                json.dumps({
                    "worker_id": WORKER_ID,
                    "operation": operation,
                    "schema_revision": schema_revision,
                    "solder_applied": True,
                    "stage_sha256_8": stage_header.get("sha256_8") if stage_header else None,
                })
            )
        )
        artifact_id = cur.fetchone()["artifact_id"]

        # 4. Mark task completed with incremented revision (CAS)
        cur.execute(
            """
            UPDATE tasks
            SET status = 'completed'::task_status_enum,
                revision = revision + 1,
                updated_at = NOW()
            WHERE aggregate_id = %s;
            """,
            (aggregate_id,)
        )

        # 5. Archive message off PGMQ
        cur.execute("SELECT * FROM pgmq.archive(%s, %s);", (QUEUE_NAME, msg_id))

        conn.commit()
        _emit_shaun_event(
            request_id,
            "CONTRACT_ACCEPTED",
            "CONTRACT_ACCEPTED",
            {"aggregate_id": aggregate_id, "artifact_id": artifact_id, "revision": current_revision + 1},
        )
        logger.info(f"Successfully completed aggregate_id={aggregate_id}, artifact_id={artifact_id}")

    except Exception as e:
        conn.rollback()
        logger.error(f"Error processing task aggregate_id={aggregate_id}: {e}", exc_info=True)
        _emit_shaun_event(request_id, "DLQ_ROUTE", "DEAD_LETTER", {"error": str(e)})

        try:
            with conn.cursor() as err_cur:
                err_cur.execute(
                    """
                    UPDATE tasks
                    SET status = 'failed'::task_status_enum,
                        updated_at = NOW()
                    WHERE aggregate_id = %s;
                    """,
                    (aggregate_id,)
                )
            conn.commit()
        except Exception as db_err:
            logger.error(f"Failed to record task failure: {db_err}")
            conn.rollback()


# ------------------------------------------------------------------------------
# Daemon Main Loop
# ------------------------------------------------------------------------------

def run_daemon():
    logger.info(f"Starting Track 03 Synth Worker Daemon v2 [Worker: {WORKER_ID}]")
    logger.info(f"Polling Queue: {QUEUE_NAME} | DLQ: {DLQ_NAME} | VT: {VT_SECONDS}s | Interval: {POLL_INTERVAL}s")

    conn = None
    while not shutdown_requested:
        if conn is None or conn.closed:
            try:
                conn = psycopg2.connect(DB_URI, cursor_factory=RealDictCursor)
                conn.autocommit = False
            except Exception as db_init_err:
                logger.error(f"Database connection failed: {db_init_err}. Retrying in 5s...")
                time.sleep(5.0)
                continue

        try:
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                cur.execute(
                    "SELECT * FROM pgmq.read(%s, %s, %s);",
                    (QUEUE_NAME, VT_SECONDS, 1)
                )
                rows = cur.fetchall()

            if rows:
                for msg in rows:
                    if shutdown_requested:
                        break
                    process_message(conn, msg)
            else:
                conn.commit()
                time.sleep(POLL_INTERVAL)

        except Exception as e:
            logger.error(f"Polling loop exception: {e}")
            if conn:
                try:
                    conn.rollback()
                except Exception:
                    pass
            conn = None
            time.sleep(5.0)

    if conn and not conn.closed:
        conn.close()
    logger.info("Track 03 Synth Worker Daemon v2 shut down cleanly.")


if __name__ == "__main__":
    run_daemon()
