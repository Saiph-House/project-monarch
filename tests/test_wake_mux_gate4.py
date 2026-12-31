#!/usr/bin/env python3
"""Gate 4 offline tests: FW-I-05 (SCENE 05) & FW-I-07 (SCENE 07) through WakeMuxRouter (#22)."""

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


def _gate4_envelope(source_id: str, idem_key: str, thunderword_notes: str) -> dict:
    return {
        "schema_version": "1.0.0",
        "event_id": "22222222-3333-4444-8555-666666666666",
        "event_type": "wake_mux.episode_state.recorded",
        "timestamp": "2026-12-31T22:00:00Z",
        "source": {
            "repo": "Saiph-House/wake-4p-lab",
            "version": "1.0.0",
            "doi": "10.5281/zenodo.25822790",
        },
        "idempotency_key": idem_key,
        "payload": {
            "source_id": source_id,
            "channel_registry": {
                "CH_00_ALP": "pgmq_track_00_alp",
                "CH_01_HCE": "pgmq_track_01_hce",
                "CH_02_SHEM": "pgmq_track_02_shem",
                "CH_03_SHAUN": "pgmq_track_03_shaun",
            },
            "scale_registry": {
                "MACRO": "Book I cycle",
                "MESO": f"Gate 4 {source_id}",
                "MICRO": "scene_dialogue_samples",
            },
            "thunderword_status": {
                "detected": False,
                "notes": thunderword_notes,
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


class TestWakeMuxGate4(unittest.TestCase):
    def test_gate4_scene05_and_scene07_route_cleanly(self) -> None:
        router = WakeMuxRouter()
        env_05 = _gate4_envelope(
            "FW-I-05",
            "gate4-fw-i-05-v1",
            "NONE (deep forensic analysis of previous crash data)",
        )
        env_07 = _gate4_envelope(
            "FW-I-07",
            "gate4-fw-i-07-v1",
            "NONE (structural collapse is internalized)",
        )

        self.assertEqual(validate_wake_mux_envelope(env_05), [])
        self.assertEqual(validate_wake_mux_envelope(env_07), [])

        res_05 = router.route(env_05, safehood_approved=True)
        res_07 = router.route(env_07, safehood_approved=True)
        self.assertEqual(res_05["status"], "ROUTED")
        self.assertEqual(res_05["queues"], CANONICAL_TRACK_QUEUES)
        self.assertEqual(res_07["status"], "ROUTED")
        self.assertEqual(res_07["queues"], CANONICAL_TRACK_QUEUES)

        dup = router.route(copy.deepcopy(env_05), safehood_approved=True)
        self.assertEqual(dup["status"], "DUPLICATE_DROPPED")

    def test_unmapped_mode_a_fields_rejected(self) -> None:
        for field in ("motif_registry", "confidence_and_evidence"):
            env = _gate4_envelope("FW-I-05", "gate4-fw-i-05-extra", "NONE")
            env["payload"][field] = {"unmapped": True}
            errors = validate_wake_mux_envelope(env)
            self.assertTrue(any(field in e for e in errors), errors)

    def test_ch03_quarantine_and_safehood_gate(self) -> None:
        router = WakeMuxRouter()
        env = _gate4_envelope("FW-I-07", "gate4-fw-i-07-guard", "NONE")
        with self.assertRaises(PermissionError):
            router.route(env, safehood_approved=False)
        with self.assertRaises(PermissionError):
            router.route(env, safehood_approved=True, shaun_allow_disk_write=True)
        with self.assertRaises(PermissionError):
            router.route(env, safehood_approved=True, shaun_allow_network=True)


if __name__ == "__main__":
    unittest.main()
