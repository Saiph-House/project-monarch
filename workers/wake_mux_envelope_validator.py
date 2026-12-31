#!/usr/bin/env python3
"""
Project Monarch: Wake-Mux Envelope v1.0.0 Draft 2020-12 Validator & Router
Validates incoming wake_mux.episode_state.recorded envelopes against
schemas/wake_mux_envelope.v1.schema.json with a stdlib fallback when
jsonschema is not installed.

Enforces:
- Strict Draft 2020-12 structure (additionalProperties: false)
- idempotency_key deduplication
- 4-track canonical routing (alp -> hce -> shem -> shaun)
- CH_03_SHAUN stateless isolation and SAFEHOOD approval gating
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

try:
    from jsonschema import Draft202012Validator

    HAS_JSONSCHEMA = True
except ImportError:
    Draft202012Validator = None
    HAS_JSONSCHEMA = False

DEFAULT_SCHEMA_PATH = (
    Path(__file__).resolve().parent.parent
    / "schemas"
    / "wake_mux_envelope.v1.schema.json"
)

CANONICAL_TRACK_QUEUES: Tuple[str, ...] = (
    "pgmq_track_00_alp",
    "pgmq_track_01_hce",
    "pgmq_track_02_shem",
    "pgmq_track_03_shaun",
)

EXPECTED_SCHEMA_VERSION = "1.0.0"
EXPECTED_EVENT_TYPE = "wake_mux.episode_state.recorded"
EXPECTED_SOURCE_REPO = "Saiph-House/wake-4p-lab"
EXPECTED_SOURCE_DOI = "10.5281/zenodo.25822790"

_UUID_RE = re.compile(
    r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$"
)
_ROOT_REQUIRED = (
    "schema_version",
    "event_id",
    "event_type",
    "timestamp",
    "source",
    "idempotency_key",
    "payload",
)
_ROOT_ALLOWED = frozenset(_ROOT_REQUIRED + ("trace_id",))
_SOURCE_REQUIRED = ("repo", "version", "doi")
_SOURCE_ALLOWED = frozenset(_SOURCE_REQUIRED)
_PAYLOAD_REQUIRED = (
    "source_id",
    "channel_registry",
    "scale_registry",
    "thunderword_status",
    "verification",
)
_PAYLOAD_ALLOWED = frozenset(_PAYLOAD_REQUIRED)
_CHANNEL_KEYS = ("CH_00_ALP", "CH_01_HCE", "CH_02_SHEM", "CH_03_SHAUN")
_SCALE_KEYS = ("MACRO", "MESO", "MICRO")
_THUNDERWORD_KEYS = ("detected", "notes")
_VERIFICATION_KEYS = ("tp", "tn", "fp", "fn", "shuffled_null_mean")


def load_wake_mux_schema(schema_path: Optional[Path] = None) -> Dict[str, Any]:
    target = schema_path or DEFAULT_SCHEMA_PATH
    return json.loads(target.read_text(encoding="utf-8"))


def _check_closed_object(
    obj: Any,
    label: str,
    required: Tuple[str, ...],
    allowed: frozenset[str],
    errors: List[str],
) -> bool:
    if not isinstance(obj, dict):
        errors.append(f"SCHEMA_ERROR [{label}]: must be an object.")
        return False
    for key in required:
        if key not in obj:
            errors.append(f"SCHEMA_ERROR [{label}]: '{key}' is a required property.")
    for key in obj:
        if key not in allowed:
            errors.append(
                f"SCHEMA_ERROR [{label}]: Additional properties are not allowed ('{key}' was unexpected)."
            )
    return True


def _stdlib_validate_envelope(envelope: Dict[str, Any]) -> List[str]:
    errors: List[str] = []
    if not _check_closed_object(
        envelope, "<root>", _ROOT_REQUIRED, _ROOT_ALLOWED, errors
    ):
        return errors

    if envelope.get("schema_version") != EXPECTED_SCHEMA_VERSION:
        errors.append(
            f"SCHEMA_ERROR [schema_version]: must equal '{EXPECTED_SCHEMA_VERSION}'."
        )
    event_id = envelope.get("event_id")
    if not isinstance(event_id, str) or not _UUID_RE.match(event_id):
        errors.append("SCHEMA_ERROR [event_id]: must be a valid UUID string.")
    if envelope.get("event_type") != EXPECTED_EVENT_TYPE:
        errors.append(
            f"SCHEMA_ERROR [event_type]: must equal '{EXPECTED_EVENT_TYPE}'."
        )
    timestamp = envelope.get("timestamp")
    if not isinstance(timestamp, str) or "T" not in timestamp:
        errors.append(
            "SCHEMA_ERROR [timestamp]: must be an ISO-8601 date-time string."
        )
    idem = envelope.get("idempotency_key")
    if not isinstance(idem, str) or len(idem) < 8:
        errors.append(
            "SCHEMA_ERROR [idempotency_key]: must be a string with minLength 8."
        )
    if "trace_id" in envelope and not isinstance(envelope["trace_id"], str):
        errors.append("SCHEMA_ERROR [trace_id]: must be a string.")

    source = envelope.get("source")
    if "source" in envelope and _check_closed_object(
        source, "source", _SOURCE_REQUIRED, _SOURCE_ALLOWED, errors
    ):
        if source.get("repo") != EXPECTED_SOURCE_REPO:
            errors.append(
                f"SCHEMA_ERROR [source.repo]: must equal '{EXPECTED_SOURCE_REPO}'."
            )
        if not isinstance(source.get("version"), str) or not source.get("version"):
            errors.append("SCHEMA_ERROR [source.version]: must be a string.")
        if source.get("doi") != EXPECTED_SOURCE_DOI:
            errors.append(
                f"SCHEMA_ERROR [source.doi]: must equal '{EXPECTED_SOURCE_DOI}'."
            )

    payload = envelope.get("payload")
    if "payload" in envelope and _check_closed_object(
        payload, "payload", _PAYLOAD_REQUIRED, _PAYLOAD_ALLOWED, errors
    ):
        if "source_id" in payload and not isinstance(payload["source_id"], str):
            errors.append("SCHEMA_ERROR [payload.source_id]: must be a string.")

        ch = payload.get("channel_registry")
        if "channel_registry" in payload and _check_closed_object(
            ch, "payload.channel_registry", _CHANNEL_KEYS, frozenset(_CHANNEL_KEYS), errors
        ):
            for k in _CHANNEL_KEYS:
                if k in ch and not isinstance(ch[k], str):
                    errors.append(
                        f"SCHEMA_ERROR [payload.channel_registry.{k}]: must be a string."
                    )

        sc = payload.get("scale_registry")
        if "scale_registry" in payload and _check_closed_object(
            sc, "payload.scale_registry", _SCALE_KEYS, frozenset(_SCALE_KEYS), errors
        ):
            for k in _SCALE_KEYS:
                if k in sc and not isinstance(sc[k], str):
                    errors.append(
                        f"SCHEMA_ERROR [payload.scale_registry.{k}]: must be a string."
                    )

        tw = payload.get("thunderword_status")
        if "thunderword_status" in payload and _check_closed_object(
            tw,
            "payload.thunderword_status",
            _THUNDERWORD_KEYS,
            frozenset(_THUNDERWORD_KEYS),
            errors,
        ):
            if "detected" in tw and not isinstance(tw["detected"], bool):
                errors.append(
                    "SCHEMA_ERROR [payload.thunderword_status.detected]: must be a boolean."
                )
            if "notes" in tw and not isinstance(tw["notes"], str):
                errors.append(
                    "SCHEMA_ERROR [payload.thunderword_status.notes]: must be a string."
                )

        vf = payload.get("verification")
        if "verification" in payload and _check_closed_object(
            vf,
            "payload.verification",
            _VERIFICATION_KEYS,
            frozenset(_VERIFICATION_KEYS),
            errors,
        ):
            for k in ("tp", "tn", "fp", "fn"):
                val = vf.get(k)
                if k in vf and (
                    not isinstance(val, int) or isinstance(val, bool) or val < 0
                ):
                    errors.append(
                        f"SCHEMA_ERROR [payload.verification.{k}]: must be an integer >= 0."
                    )
            mean_val = vf.get("shuffled_null_mean")
            if "shuffled_null_mean" in vf and (
                not isinstance(mean_val, (int, float))
                or isinstance(mean_val, bool)
                or mean_val < 0
                or mean_val > 1
            ):
                errors.append(
                    "SCHEMA_ERROR [payload.verification.shuffled_null_mean]: must be a number in [0, 1]."
                )

    return errors


def validate_wake_mux_envelope(
    envelope: Dict[str, Any],
    schema: Optional[Dict[str, Any]] = None,
) -> List[str]:
    """Validate a Wake-Mux v1.0.0 envelope dict against Draft 2020-12 schema."""
    errors: List[str] = []
    if HAS_JSONSCHEMA:
        active_schema = schema or load_wake_mux_schema()
        validator = Draft202012Validator(active_schema)
        for err in sorted(validator.iter_errors(envelope), key=lambda e: list(e.path)):
            path_str = ".".join(str(p) for p in err.path) or "<root>"
            errors.append(f"SCHEMA_ERROR [{path_str}]: {err.message}")
    else:
        errors.extend(_stdlib_validate_envelope(envelope))
    return errors


class WakeMuxRouter:
    """Routes validated Wake-Mux envelopes across 00_alp..03_shaun with dedupe and guardrails."""

    def __init__(self, seen_keys: Optional[Set[str]] = None) -> None:
        self._seen_keys: Set[str] = seen_keys if seen_keys is not None else set()

    def route(
        self,
        envelope: Dict[str, Any],
        *,
        safehood_approved: bool = False,
        shaun_allow_disk_write: bool = False,
        shaun_allow_network: bool = False,
    ) -> Dict[str, Any]:
        errors = validate_wake_mux_envelope(envelope)
        if errors:
            raise ValueError(f"OPCODE_ORING_STOP: {'; '.join(errors)}")

        idem_key = envelope["idempotency_key"]
        if idem_key in self._seen_keys:
            return {
                "status": "DUPLICATE_DROPPED",
                "idempotency_key": idem_key,
                "queues": (),
            }

        if not safehood_approved:
            raise PermissionError(
                "SAFEHOOD_GATE_LOCKED: approval required before downstream queue handoff."
            )

        if shaun_allow_disk_write or shaun_allow_network:
            raise PermissionError(
                "CH03_QUARANTINE_VIOLATION: CH_03_SHAUN must remain stateless (no disk write, no network)."
            )

        self._seen_keys.add(idem_key)
        return {
            "status": "ROUTED",
            "idempotency_key": idem_key,
            "source_id": envelope["payload"]["source_id"],
            "queues": CANONICAL_TRACK_QUEUES,
        }
