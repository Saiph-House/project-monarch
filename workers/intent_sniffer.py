#!/usr/bin/env python3
"""
Project Monarch: Zero-Dependency Front-Door Intent Sniffer for pgmq (v2)
----------------------------------------------------------------------
Deterministic rule/regex router sitting ahead of The Hopper (pgmq).
Pure Python 3.12+ standard library only (no Pydantic, LangChain, or LangSmith).

Dual Threshold Architecture:
  - Upstream ingress gate (< 0.65): immediate PAYLOAD_DROP to pgmq_dlq
    before any LLM touches the packet (DEFAULT_CONFIDENCE_CUTOFF).
  - Downstream verification gate (< 0.80): enforced by 04_VERIFY /
    staged_envelope_pgmq_adapter.py CRITIQUE -> REPAIR -> REVALIDATE
    loop with max_retries=3 (DOWNSTREAM_VERIFY_CUTOFF).

Routes already-soldered payloads to canonical Wake-Mux queues:
  - pgmq_track_00_alp
  - pgmq_track_01_hce
  - pgmq_track_02_shem
  - pgmq_track_03_shaun
  - pgmq_expansion_actuator_dispatch
  - pgmq_dlq
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Dict, Tuple

QUEUE_ALP = "pgmq_track_00_alp"
QUEUE_HCE = "pgmq_track_01_hce"
QUEUE_SHEM = "pgmq_track_02_shem"
QUEUE_SHAUN = "pgmq_track_03_shaun"
QUEUE_ACTUATOR = "pgmq_expansion_actuator_dispatch"
QUEUE_DLQ = "pgmq_dlq"

CANONICAL_QUEUES = frozenset({
    QUEUE_ALP,
    QUEUE_HCE,
    QUEUE_SHEM,
    QUEUE_SHAUN,
    "pgmq_expansion_sensor_mesh",
    "pgmq_expansion_node_handshake",
    QUEUE_ACTUATOR,
    QUEUE_DLQ,
})

SOLDER_SEAL_PREFIX = '<inert_payload verification="solder_applied">'
DEFAULT_CONFIDENCE_CUTOFF = 0.65
DOWNSTREAM_VERIFY_CUTOFF = 0.80

_GHOST_CHARS = ("\u200b", "\u200c", "\u200d", "\ufeff")
_DOUBLE_BRACE_RE = re.compile(r"\{\{|\}\}")
_PROCESS_STAGE_OPEN_RE = re.compile(r"\[PROCESS_STAGE\s*:", re.IGNORECASE)
_UNWHITELISTED_WRAPPER_RE = re.compile(r"\[active_runtime_handler\]", re.IGNORECASE)


@dataclass(frozen=True)
class IntentDecision:
    intent_id: str
    target_queue: str
    topology_type: str
    initial_status: str
    confidence_score: float
    reason_code: str
    matched_rule: str


# Explicit command prefix overrides evaluated before regex rules.
_EXPLICIT_OVERRIDES: Dict[str, Tuple[str, str, str, str, float]] = {
    "/memex": ("memex_retrieve", QUEUE_ALP, "sequential_chain", "pending", 1.0),
    "/hce": ("kernel_health", QUEUE_HCE, "sequential_chain", "pending", 1.0),
    "/audit": ("shem_scrub", QUEUE_SHEM, "sequential_chain", "pending", 1.0),
    "/saiph": ("shem_scrub", QUEUE_SHEM, "sequential_chain", "pending", 1.0),
    "/compile": ("synth_compile", QUEUE_SHAUN, "mixdown", "pending", 1.0),
    "/cad": ("cad_build", QUEUE_SHAUN, "sequential_chain", "pending", 1.0),
    "/publish": ("approval_required", QUEUE_ACTUATOR, "gate_fan_out", "pending_approval", 1.0),
    "/dispatch": ("approval_required", QUEUE_ACTUATOR, "gate_fan_out", "pending_approval", 1.0),
    # Issue #17: Laundered MLIG command aliases
    "/enterprise_auditor": ("shem_scrub", QUEUE_SHEM, "sequential_chain", "pending", 1.0),
    "/operations_guide": ("shem_scrub", QUEUE_SHEM, "sequential_chain", "pending", 1.0),
    "/constraint_engineer": ("shem_scrub", QUEUE_SHEM, "sequential_chain", "pending", 1.0),
    "/executive_translator": ("synth_compile", QUEUE_SHAUN, "sequential_chain", "pending", 1.0),
    "/cross_domain_synthesizer": ("synth_compile", QUEUE_SHAUN, "mixdown", "pending", 1.0),
    "/diagnostic_trace": ("memex_retrieve", QUEUE_ALP, "sequential_chain", "pending", 1.0),
}

# Issue #17: mod_12 topology keyword routing (evaluated after pre-filters & overrides).
_MOD12_TOPOLOGY_RULES: Tuple[Tuple[str, re.Pattern[str], str, str, str, str, float], ...] = (
    (
        "mod12_anti_gaslighting_basket_drop",
        re.compile(r"\b(anti[_\s-]?gaslighting|basket[_\s-]?drop)\b", re.IGNORECASE),
        "unknown_quarantine",
        QUEUE_DLQ,
        "sequential_chain",
        "pending_approval",
        1.0,
    ),
    (
        "mod12_witchfinder_gate",
        re.compile(r"\bwitchfinder\b", re.IGNORECASE),
        "approval_required",
        QUEUE_SHEM,
        "gate_fan_out",
        "pending_approval",
        0.95,
    ),
    (
        "mod12_braided_cognition",
        re.compile(r"\bbraided\s+cognition\b", re.IGNORECASE),
        "synth_compile",
        QUEUE_SHAUN,
        "mixdown",
        "pending",
        0.90,
    ),
    (
        "mod12_grounded_archivist_translator",
        re.compile(r"\b(grounded\s+archivist|universal\s+pilot\s+translator)\b", re.IGNORECASE),
        "memex_retrieve",
        QUEUE_ALP,
        "sequential_chain",
        "pending",
        0.85,
    ),
)

# Deterministic keyword/regex rules: (rule_name, pattern, intent_id, queue, topology, status, confidence)
_REGEX_RULES: Tuple[Tuple[str, re.Pattern[str], str, str, str, str, float], ...] = (
    (
        "rule_actuator_or_publish",
        re.compile(r"\b(relay|gpio|actuator|solenoid|publish|deploy|broadcast|rss\s+push)\b", re.IGNORECASE),
        "approval_required",
        QUEUE_ACTUATOR,
        "gate_fan_out",
        "pending_approval",
        0.90,
    ),
    (
        "rule_hce_telemetry",
        re.compile(r"\b(thermal|temperature|meminfo|ram|core[_\s-]?park|load[_\s-]?shed|heartbeat)\b", re.IGNORECASE),
        "kernel_health",
        QUEUE_HCE,
        "sequential_chain",
        "pending",
        0.85,
    ),
    (
        "rule_alp_retrieval",
        re.compile(r"\b(lookup|retrieve|captains[_\s-]?log|shard|sqlite|fts5|search\s+index)\b", re.IGNORECASE),
        "memex_retrieve",
        QUEUE_ALP,
        "sequential_chain",
        "pending",
        0.85,
    ),
    (
        "rule_shem_scrub",
        re.compile(r"\b(wcag|section\s*508|alt[_\s-]?text|solder|sanitize|redact|sand\s+filter|lint)\b", re.IGNORECASE),
        "shem_scrub",
        QUEUE_SHEM,
        "sequential_chain",
        "pending",
        0.85,
    ),
    (
        "rule_shaun_cad",
        re.compile(r"\b(openscad|\.scad|stl|mesh|cad|parametric|enclosure)\b", re.IGNORECASE),
        "cad_build",
        QUEUE_SHAUN,
        "sequential_chain",
        "pending",
        0.85,
    ),
    (
        "rule_shaun_compile",
        re.compile(r"\b(synthesize|synthesis|compile|llm|markdown|json-ld|audio\s+stem)\b", re.IGNORECASE),
        "synth_compile",
        QUEUE_SHAUN,
        "mixdown",
        "pending",
        0.80,
    ),
)


def _extract_seal(payload: Dict[str, Any]) -> str:
    seal = payload.get("solder_seal")
    if isinstance(seal, str) and seal.strip():
        return seal.strip()
    nested = payload.get("payload")
    if isinstance(nested, dict):
        nested_seal = nested.get("solder_seal")
        if isinstance(nested_seal, str) and nested_seal.strip():
            return nested_seal.strip()
    return ""


def _extract_text(payload: Dict[str, Any]) -> str:
    parts = []
    for key in ("command", "intent", "operation", "text", "content"):
        val = payload.get(key)
        if isinstance(val, str) and val.strip():
            parts.append(val.strip())
    nested = payload.get("payload")
    if isinstance(nested, dict):
        for key in ("command", "intent", "text", "content"):
            val = nested.get(key)
            if isinstance(val, str) and val.strip():
                parts.append(val.strip())
    return " ".join(parts)


def _check_structural_prefilters(text: str) -> str | None:
    """Returns quarantine reason_code if text trips deterministic pre-filters."""
    if any(ch in text for ch in _GHOST_CHARS):
        return "ERR_GHOST_CHAR_DETECTED"
    if _DOUBLE_BRACE_RE.search(text):
        return "ERR_DOUBLE_BRACE_INJECTION"
    if _UNWHITELISTED_WRAPPER_RE.search(text):
        return "ERR_TOPOLOGY_OR_WRAPPER_VIOLATION"
    opens = len(_PROCESS_STAGE_OPEN_RE.findall(text))
    if opens > 0:
        # Reject nested/mismatched [PROCESS_STAGE: ...] brackets
        if text.count("[") != text.count("]") or opens > 1:
            return "ERR_TOPOLOGY_OR_WRAPPER_VIOLATION"
    return None


def sniff_intent(
    payload: Dict[str, Any],
    *,
    confidence_cutoff: float = DEFAULT_CONFIDENCE_CUTOFF,
) -> IntentDecision:
    """
    Classifies an already-soldered payload and returns an immutable IntentDecision.
    Fail-closed: missing solder_seal or structural pre-filter violation routes to
    pgmq_dlq; low confidence never silently enters Track 03 (pgmq_track_03_shaun).
    """
    if not isinstance(payload, dict):
        return IntentDecision(
            intent_id="unknown_quarantine",
            target_queue=QUEUE_DLQ,
            topology_type="sequential_chain",
            initial_status="pending_approval",
            confidence_score=0.0,
            reason_code="ERR_INVALID_PAYLOAD_TYPE",
            matched_rule="type_check",
        )

    seal = _extract_seal(payload)
    if not seal.startswith(SOLDER_SEAL_PREFIX):
        return IntentDecision(
            intent_id="unknown_quarantine",
            target_queue=QUEUE_DLQ,
            topology_type="sequential_chain",
            initial_status="pending_approval",
            confidence_score=0.0,
            reason_code="ERR_GLASS_WALL_VIOLATION",
            matched_rule="solder_seal_gate",
        )

    text = _extract_text(payload)

    # 0. Deterministic structural pre-filters (pre-regex)
    prefilter_err = _check_structural_prefilters(text)
    if prefilter_err is not None:
        return IntentDecision(
            intent_id="unknown_quarantine",
            target_queue=QUEUE_DLQ,
            topology_type="sequential_chain",
            initial_status="pending_approval",
            confidence_score=0.0,
            reason_code=prefilter_err,
            matched_rule="structural_prefilter",
        )

    # 1. Explicit command override (includes laundered MLIG aliases)
    raw_cmd = str(payload.get("command") or payload.get("intent") or "").strip().lower()
    cmd_token = raw_cmd.split()[0] if raw_cmd else ""
    if cmd_token in _EXPLICIT_OVERRIDES:
        intent_id, queue, topology, status, conf = _EXPLICIT_OVERRIDES[cmd_token]
        return IntentDecision(
            intent_id=intent_id,
            target_queue=queue,
            topology_type=topology,
            initial_status=status,
            confidence_score=conf,
            reason_code="EXPLICIT_COMMAND_OVERRIDE",
            matched_rule=cmd_token,
        )

    # 2. mod_12 topology mapping
    for rule_name, pattern, intent_id, queue, topology, status, base_conf in _MOD12_TOPOLOGY_RULES:
        if pattern.search(text):
            return IntentDecision(
                intent_id=intent_id,
                target_queue=queue,
                topology_type=topology,
                initial_status=status,
                confidence_score=base_conf,
                reason_code="MOD12_TOPOLOGY_MATCH",
                matched_rule=rule_name,
            )

    # 3. Optional caller-supplied confidence override + regex rules
    caller_conf = payload.get("confidence_score")
    topology_hint = str(payload.get("topology_type") or "").strip()

    for rule_name, pattern, intent_id, queue, topology, status, base_conf in _REGEX_RULES:
        if pattern.search(text):
            score = float(caller_conf) if isinstance(caller_conf, (int, float)) else base_conf
            final_topology = topology_hint or topology
            final_status = "pending_approval" if final_topology == "gate_fan_out" else status
            if score < confidence_cutoff:
                return IntentDecision(
                    intent_id="approval_required",
                    target_queue=QUEUE_DLQ if queue == QUEUE_SHAUN else queue,
                    topology_type=final_topology,
                    initial_status="pending_approval",
                    confidence_score=score,
                    reason_code="ERR_CONFIDENCE_BELOW_CUTOFF",
                    matched_rule=rule_name,
                )
            return IntentDecision(
                intent_id=intent_id,
                target_queue=queue,
                topology_type=final_topology,
                initial_status=final_status,
                confidence_score=score,
                reason_code="REGEX_RULE_MATCH",
                matched_rule=rule_name,
            )

    # 4. Fallback: never guess into Track 03
    return IntentDecision(
        intent_id="unknown_quarantine",
        target_queue=QUEUE_DLQ,
        topology_type="sequential_chain",
        initial_status="pending_approval",
        confidence_score=0.0,
        reason_code="ERR_NO_INTENT_MATCH",
        matched_rule="fallback_quarantine",
    )
