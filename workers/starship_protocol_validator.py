#!/usr/bin/env python3
"""
Project Monarch: Starship Protocol Draft 2020-12 Validator
Validates per-utterance Starship Protocol dialogue manifests against
schemas/starship_protocol_dialogue.schema.json with a stdlib fallback when
jsonschema is not installed.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional

try:
    from jsonschema import Draft202012Validator
    HAS_JSONSCHEMA = True
except ImportError:
    Draft202012Validator = None
    HAS_JSONSCHEMA = False

DEFAULT_SCHEMA_PATH = (
    Path(__file__).resolve().parent.parent / "schemas" / "starship_protocol_dialogue.schema.json"
)

SPEAKER_PROFILES: Dict[str, Dict[str, Any]] = {
    "ue_prime": {
        "persona": "V1 Prime (The Glitch)",
        "host_slot": "tripartite_persona",
        "interrupt_authority": False,
    },
    "ue_admin": {
        "persona": "V2 Admin (The Patch / Speaker A — Sovereign Pilot)",
        "host_slot": "host_1_sovereign_pilot",
        "interrupt_authority": False,
    },
    "ue_sage": {
        "persona": "V3 Sage (System Sage)",
        "host_slot": "tripartite_persona",
        "interrupt_authority": False,
    },
    "cd_cassie": {
        "persona": "Node Cassie (Speaker B — Cassie The Duck)",
        "host_slot": "host_2_cassie_duck",
        "interrupt_authority": True,
    },
}

_VALID_SPEAKERS = frozenset(SPEAKER_PROFILES.keys())
_VALID_HOST_SLOTS = frozenset({"host_1_sovereign_pilot", "host_2_cassie_duck", "tripartite_persona"})
_VALID_TTS = frozenset({"xtts_v2", "piper"})
_VALID_LUFS = frozenset({-23, -14})
_REQUIRED_ROOT = (
    "spec",
    "protocol",
    "work_item_id",
    "objective",
    "target_formats",
    "acoustic_baseline",
    "loudness_target_lufs",
    "tts_engine",
    "verified_script_body",
    "turns",
)


def load_starship_schema(schema_path: Optional[Path] = None) -> Dict[str, Any]:
    target = schema_path or DEFAULT_SCHEMA_PATH
    return json.loads(target.read_text(encoding="utf-8"))


def _stdlib_validate_structure(manifest: Dict[str, Any]) -> List[str]:
    errors: List[str] = []
    if not isinstance(manifest, dict):
        return ["SCHEMA_ERROR [<root>]: manifest must be a dict."]
    for key in _REQUIRED_ROOT:
        if key not in manifest:
            errors.append(f"SCHEMA_ERROR [<root>]: '{key}' is a required property.")
    if errors:
        return errors

    if manifest["spec"] != "TS-WAKEMUX-2026-V1":
        errors.append("SCHEMA_ERROR [spec]: must equal 'TS-WAKEMUX-2026-V1'.")
    if manifest["protocol"] != "STARSHIP_PROTOCOL_V1":
        errors.append("SCHEMA_ERROR [protocol]: must equal 'STARSHIP_PROTOCOL_V1'.")
    if manifest["loudness_target_lufs"] not in _VALID_LUFS:
        errors.append("SCHEMA_ERROR [loudness_target_lufs]: must be -23 or -14.")
    if manifest["tts_engine"] not in _VALID_TTS:
        errors.append("SCHEMA_ERROR [tts_engine]: must be 'xtts_v2' or 'piper'.")
    turns = manifest.get("turns")
    if not isinstance(turns, list) or not turns:
        errors.append("SCHEMA_ERROR [turns]: must be a non-empty list.")
        return errors

    for idx, turn in enumerate(turns):
        if turn.get("speaker_tag") not in _VALID_SPEAKERS:
            errors.append(f"SCHEMA_ERROR [turns.{idx}.speaker_tag]: invalid speaker_tag.")
        if turn.get("host_slot") not in _VALID_HOST_SLOTS:
            errors.append(f"SCHEMA_ERROR [turns.{idx}.host_slot]: invalid host_slot.")
        if turn.get("interrupt_authority_invoked"):
            if turn.get("speaker_tag") != "cd_cassie" or turn.get("host_slot") != "host_2_cassie_duck":
                errors.append(f"SCHEMA_ERROR [turns.{idx}]: only cd_cassie may invoke interrupt authority.")
            if not isinstance(turn.get("interrupt_target_turn"), int) or turn["interrupt_target_turn"] < 0:
                errors.append(f"SCHEMA_ERROR [turns.{idx}.interrupt_target_turn]: required integer >= 0.")
    return errors


def validate_starship_manifest(
    manifest: Dict[str, Any],
    schema: Optional[Dict[str, Any]] = None,
) -> List[str]:
    errors: List[str] = []
    if HAS_JSONSCHEMA:
        active_schema = schema or load_starship_schema()
        validator = Draft202012Validator(active_schema)
        for err in sorted(validator.iter_errors(manifest), key=lambda e: list(e.path)):
            path_str = ".".join(str(p) for p in err.path) or "<root>"
            errors.append(f"SCHEMA_ERROR [{path_str}]: {err.message}")
    else:
        errors.extend(_stdlib_validate_structure(manifest))

    if errors:
        return errors

    turns = manifest.get("turns", [])
    for expected_idx, turn in enumerate(turns):
        actual_idx = turn.get("turn_index")
        if actual_idx != expected_idx:
            errors.append(
                f"TURN_SEQUENCE_ERROR: Expected turn_index={expected_idx}, got {actual_idx}."
            )
        if turn.get("interrupt_authority_invoked"):
            target_turn = turn.get("interrupt_target_turn")
            if target_turn is None or target_turn >= expected_idx:
                errors.append(
                    f"INTERRUPT_TARGET_ERROR: Turn {expected_idx} cannot interrupt turn {target_turn}."
                )
    return errors


def build_validated_audio_stem_manifest(
    inert_body: str,
    objective: str,
    work_item_id: str,
    turns: Optional[List[Dict[str, Any]]] = None,
    tts_engine: str = "xtts_v2",
    loudness_target_lufs: float = -23,
) -> Dict[str, Any]:
    resolved_turns = turns if turns is not None else [
        {
            "turn_index": 0,
            "speaker_tag": "ue_admin",
            "host_slot": "host_1_sovereign_pilot",
            "utterance_text": inert_body,
            "interrupt_authority_invoked": False,
        }
    ]
    manifest: Dict[str, Any] = {
        "spec": "TS-WAKEMUX-2026-V1",
        "protocol": "STARSHIP_PROTOCOL_V1",
        "work_item_id": work_item_id,
        "objective": objective or "Saiph House Audio Stem Compilation",
        "target_formats": ["wav", "mp3"],
        "acoustic_baseline": "60-250 Hz Soul Pedal Tones / 92 BPM",
        "loudness_target_lufs": loudness_target_lufs,
        "tts_engine": tts_engine,
        "verified_script_body": inert_body,
        "turns": resolved_turns,
    }
    errors = validate_starship_manifest(manifest)
    if errors:
        raise ValueError(f"OPCODE_ORING_STOP: {'; '.join(errors)}")
    return manifest
