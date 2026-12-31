#!/usr/bin/env python3
"""Offline tests for schemas/wake_mux_envelope.v1.schema.json and WakeMuxRouter (#20)."""

from __future__ import annotations

import copy
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from workers.wake_mux_envelope_validator import (
    CANONICAL_TRACK_QUEUES,
    WakeMuxRouter,
    validate_wake_mux_envelope,
)


def _sample_envelope(source_id: str = "FW-I-05", idem_key: str = "wake-mux-fw-i-05-0001") -> dict:
    return {
        "schema_version": "1.0.0",
        "event_id": "11111111-2222-4333-8444-555555555555",
        "event_type": "wake_mux.episode_state.recorded",
        "timestamp": "2026-12-31T17:30:00Z",
        "source": {
            "repo": "Saiph-House/wake-4p-lab",
            "version": "1.0.0",
            "doi": "10.5281/zenodo.25822790",
        },
        "idempotency_key": idem_key,
        "payload": {
            "source_id": source_id,
            "channel_registry": {
                "CH_00_ALP": "retrieval",
                "CH_01_HCE": "watchdog",
                "CH_02_SHEM": "validation",
                "CH_03_SHAUN": "stateless_math",
            },
            "scale_registry": {
                "MACRO": "Book I cycle",
                "MESO": f"Episode {source_id}",
                "MICRO": "bigram token span",
            },
            "thunderword_status": {
                "detected": False,
                "notes": "No thunderword anchor in fixture.",
            },
            "verification": {
                "tp": 3 if source_id == "FW-I-05" else 6,
                "tn": 5 if source_id == "FW-I-05" else 6,
                "fp": 0,
                "fn": 0,
                "shuffled_null_mean": 0.0,
            },
        },
    }


class TestWakeMuxEnvelopeSchema(unittest.TestCase):
    def test_valid_fw_i_05_and_fw_i_07(self) -> None:
        self.assertEqual(validate_wake_mux_envelope(_sample_envelope("FW-I-05")), [])
        self.assertEqual(
            validate_wake_mux_envelope(_sample_envelope("FW-I-07", "wake-mux-fw-i-07-0001")),
            [],
        )

    def test_missing_required_field_fails(self) -> None:
        env = _sample_envelope()
        del env["idempotency_key"]
        errors = validate_wake_mux_envelope(env)
        self.assertTrue(any("idempotency_key" in e for e in errors), errors)

    def test_additional_properties_rejected(self) -> None:
        env = _sample_envelope()
        env["unexpected_extra"] = "nope"
        errors = validate_wake_mux_envelope(env)
        self.assertTrue(any("unexpected_extra" in e for e in errors), errors)

    def test_invalid_source_doi_rejected(self) -> None:
        env = _sample_envelope()
        env["source"]["doi"] = "10.5281/zenodo.00000000"
        errors = validate_wake_mux_envelope(env)
        self.assertTrue(any("doi" in e for e in errors), errors)

    def test_router_routes_once_and_deduplicates(self) -> None:
        router = WakeMuxRouter()
        env = _sample_envelope("FW-I-05", "wake-mux-idem-key-1234")
        first = router.route(env, safehood_approved=True)
        self.assertEqual(first["status"], "ROUTED")
        self.assertEqual(first["queues"], CANONICAL_TRACK_QUEUES)

        second = router.route(copy.deepcopy(env), safehood_approved=True)
        self.assertEqual(second["status"], "DUPLICATE_DROPPED")
        self.assertEqual(second["queues"], ())

    def test_router_enforces_safehood_gate_and_ch03_quarantine(self) -> None:
        router = WakeMuxRouter()
        env = _sample_envelope("FW-I-07", "wake-mux-idem-key-5678")
        with self.assertRaises(PermissionError):
            router.route(env, safehood_approved=False)
        with self.assertRaises(PermissionError):
            router.route(env, safehood_approved=True, shaun_allow_disk_write=True)
        with self.assertRaises(PermissionError):
            router.route(env, safehood_approved=True, shaun_allow_network=True)


if __name__ == "__main__":
    unittest.main()
