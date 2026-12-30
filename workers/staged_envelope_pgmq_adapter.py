#!/usr/bin/env python3
"""
Saiph House Engineering — StagedEnvelope <-> PostgreSQL pgmq Adapter
Bridges Book 3 (staged_envelope_bridge.py / fsm_self_healing.py)
with Project Monarch (The Hopper / pgmq) & Wake-Mux (TS-WAKEMUX-2026-V1).
Custody State: REPO_PROMOTED (workers/staged_envelope_pgmq_adapter.py)
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

DEFAULT_QUEUE = "pgmq_track_02_shem"
DLQ_QUEUE = "pgmq_dlq"
DEFAULT_WIP_CAP = 3
DEFAULT_VISIBILITY_TIMEOUT_SEC = int(os.getenv("VISIBILITY_TIMEOUT_SEC", "300"))
DEFAULT_MAX_RETRIES = 3

VALID_FSM_STATES = (
    "01_RECEIVED",
    "02_VALIDATE",
    "03_EXECUTE",
    "04_VERIFY",
    "05_HALT",
    "CONTRACT_ACCEPTED",
    "DEAD_LETTER",
)

HEADER_RE = re.compile(
    r"=== STAGE_HEADER ===\s*(?P<header>\{.*?\})\s*"
    r"=== CARRIER_BRIDGE ===\s*(?P<carrier>[^\r\n]+)\s*"
    r"=== DATA_PAYLOAD ===\s*(?P<payload>\{.*\})",
    re.DOTALL,
)


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def compute_sha256_8(data: Dict[str, Any]) -> str:
    canonical = json.dumps(data, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()[:8]


@dataclass
class ProductionEventEnvelope:
    """Append-only event record for flight_recorder.jsonl."""

    event_id: str
    workflow_id: str
    parent_contract_id: Optional[str]
    event_type: str
    skill_name: str
    state: str
    attempt: int
    sequence: int
    timestamp: str
    payload: Dict[str, Any] = field(default_factory=dict)


def append_flight_recorder(path: Path, event: ProductionEventEnvelope) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(asdict(event), sort_keys=True) + "\n")


def pack_staged_envelope(
    bridge_id: str,
    sequence_id: int,
    origin_step: str,
    destination_step: str,
    data_payload: Dict[str, Any],
    carrier_bridge: str = "FSM_STAGE_TRANSITION_ACK",
    timestamp: Optional[str] = None,
) -> Tuple[Dict[str, Any], str]:
    """Builds the structured staged_envelope dict and its 3-part wire string."""
    ts = timestamp or utc_now_iso()
    checksum = compute_sha256_8(data_payload)
    header = {
        "bridge_id": bridge_id,
        "sequence_id": sequence_id,
        "origin_step": origin_step,
        "destination_step": destination_step,
        "timestamp": ts,
        "sha256_8": checksum,
    }
    wire_text = (
        "=== STAGE_HEADER ===\n"
        f"{json.dumps(header, sort_keys=True)}\n"
        "=== CARRIER_BRIDGE ===\n"
        f"{carrier_bridge}\n"
        "=== DATA_PAYLOAD ===\n"
        f"{json.dumps(data_payload, sort_keys=True)}"
    )
    envelope = {
        "stage_header": header,
        "carrier_bridge": carrier_bridge,
        "data_payload": data_payload,
    }
    return envelope, wire_text


def unpack_and_strip(wire_text: str) -> Dict[str, Any]:
    """
    Verifies the 8-char SHA-256 checksum inside STAGE_HEADER and strips
    CARRIER_BRIDGE before returning the clean typed envelope.
    """
    match = HEADER_RE.search(wire_text.strip())
    if not match:
        raise ValueError("ERR_ENVELOPE_FORMAT: Missing required 3-part staged envelope sections.")

    header = json.loads(match.group("header"))
    payload = json.loads(match.group("payload"))

    expected = header.get("sha256_8")
    actual = compute_sha256_8(payload)
    if expected != actual:
        raise ValueError(f"ERR_CHECKSUM_MISMATCH: Expected {expected}, got {actual}.")

    return {
        "stage_header": header,
        "data_payload": payload,
    }


def build_pgmq_packet(
    staged_envelope: Dict[str, Any],
    *,
    identity: Optional[str] = None,
    workflow_id: Optional[str] = None,
    parent_contract_id: Optional[str] = None,
    source: str = "hopper_watcher_v1",
    queue: str = DEFAULT_QUEUE,
    wip_cap: int = DEFAULT_WIP_CAP,
    visibility_timeout_sec: int = DEFAULT_VISIBILITY_TIMEOUT_SEC,
    permissions: str = "local_only",
    transformations: Optional[List[str]] = None,
    confidence_score: float = 1.0,
) -> Dict[str, Any]:
    """Wraps a StagedEnvelope inside the 8-Field First-Class Object + pgmq envelope."""
    return {
        "pgmq_envelope": {
            "queue": queue,
            "wip_cap": wip_cap,
            "visibility_timeout_sec": visibility_timeout_sec,
            "atu_state": "CREATED",
            "dlq_target": DLQ_QUEUE,
        },
        "first_class_object": {
            "identity": identity or str(uuid.uuid4()),
            "type": "validated_task_payload",
            "source": source,
            "parent_child_lineage": {
                "parent_contract_id": parent_contract_id,
                "workflow_id": workflow_id or str(uuid.uuid4()),
            },
            "transformations": transformations
            or ["schrodingers_sandbox_4_byte_sniff", "industrial_solder_applied"],
            "confidence_score": confidence_score,
            "permissions": permissions,
        },
        "staged_envelope": staged_envelope,
    }


def validate_data_payload(payload: Dict[str, Any]) -> Tuple[bool, Optional[str]]:
    """Fail-closed schema check matching Track 02 -> Track 03 expectations."""
    required = ("solder_seal", "o_ring_status", "fsm_state")
    for key in required:
        if key not in payload:
            return False, f"ERR_MISSING_KEY:{key}"
        if payload[key] is None or str(payload[key]).strip() == "":
            return False, f"ERR_EMPTY_FIELD:{key}"

    if not str(payload["solder_seal"]).startswith('<inert_payload verification="solder_applied">'):
        return False, "ERR_GLASS_WALL_VIOLATION:missing_solder_seal"

    if payload["o_ring_status"] != "PASS":
        return False, "ERR_OPCODE_ORING_STOP"

    return True, None


def run_fsm_with_repair(
    packet: Dict[str, Any],
    *,
    repair_fn: Optional[Callable[[Dict[str, Any], str], Dict[str, Any]]] = None,
    max_retries: int = DEFAULT_MAX_RETRIES,
    flight_recorder_path: Optional[Path] = None,
) -> Dict[str, Any]:
    """
    Executes the 5-state fail-closed FSM with silent CRITIQUE -> REPAIR -> REVALIDATE
    (max_retries=3). Routes exhausted failures to pgmq_dlq / DEAD_LETTER.
    """
    fco = packet["first_class_object"]
    header = packet["staged_envelope"]["stage_header"]
    payload = dict(packet["staged_envelope"]["data_payload"])
    wf_id = fco["parent_child_lineage"]["workflow_id"]
    parent_id = fco["parent_child_lineage"]["parent_contract_id"]
    seq = int(header.get("sequence_id", 1))

    def log_event(event_type: str, state: str, attempt: int, extra: Dict[str, Any]) -> None:
        if flight_recorder_path is not None:
            append_flight_recorder(
                flight_recorder_path,
                ProductionEventEnvelope(
                    event_id=str(uuid.uuid4()),
                    workflow_id=wf_id,
                    parent_contract_id=parent_id,
                    event_type=event_type,
                    skill_name="staged_envelope_pgmq_adapter",
                    state=state,
                    attempt=attempt,
                    sequence=seq,
                    timestamp=utc_now_iso(),
                    payload=extra,
                ),
            )

    payload["fsm_state"] = "01_RECEIVED"
    log_event("STATE_ENTER", "01_RECEIVED", 0, {"bridge_id": header.get("bridge_id")})

    for attempt in range(1, max_retries + 1):
        payload["attempt"] = attempt
        payload["max_retries"] = max_retries
        payload["fsm_state"] = "02_VALIDATE"
        ok, reason = validate_data_payload(payload)
        if ok:
            payload["fsm_state"] = "04_VERIFY"
            log_event("VERIFY_PASS", "04_VERIFY", attempt, {"sha256_8": compute_sha256_8(payload)})
            payload["fsm_state"] = "CONTRACT_ACCEPTED"
            packet["pgmq_envelope"]["atu_state"] = "VERIFIED"
            packet["staged_envelope"]["data_payload"] = payload
            packet["staged_envelope"]["stage_header"]["sha256_8"] = compute_sha256_8(payload)
            log_event("CONTRACT_ACCEPTED", "CONTRACT_ACCEPTED", attempt, {"route": "archive"})
            return {"status": "CONTRACT_ACCEPTED", "route": "archive", "packet": packet}

        log_event(
            "CRITIQUE",
            "05_HALT",
            attempt,
            {"contract": "rejection_notice_v1", "reason_code": reason},
        )
        if repair_fn is None or attempt >= max_retries:
            break

        seq += 1
        payload = repair_fn(payload, reason or "ERR_UNKNOWN")
        log_event(
            "REPAIR",
            "03_EXECUTE",
            attempt,
            {"contract": "retry_request_v1", "sequence_id": seq},
        )

    payload["fsm_state"] = "DEAD_LETTER"
    packet["pgmq_envelope"]["atu_state"] = "EXPIRED"
    packet["staged_envelope"]["data_payload"] = payload
    packet["staged_envelope"]["stage_header"]["sequence_id"] = seq
    log_event("DLQ_ROUTE", "DEAD_LETTER", max_retries, {"dlq_target": DLQ_QUEUE})
    return {"status": "DEAD_LETTER", "route": DLQ_QUEUE, "packet": packet}
