#!/usr/bin/env python3
"""
Offline verification suite (compatible with pytest and python3 -m unittest)
for workers/staged_envelope_pgmq_adapter.py.
"""

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "workers"))

import staged_envelope_pgmq_adapter as adapter


class TestStagedEnvelopePgmqAdapter(unittest.TestCase):
    def test_pack_unpack_and_checksum_verification(self) -> None:
        payload = {
            "solder_seal": '<inert_payload verification="solder_applied">clean</inert_payload>',
            "o_ring_status": "PASS",
            "fsm_state": "01_RECEIVED",
        }
        env, wire = adapter.pack_staged_envelope(
            bridge_id="br-02-03",
            sequence_id=1,
            origin_step="track_02_shem",
            destination_step="track_03_synth",
            data_payload=payload,
        )
        unpacked = adapter.unpack_and_strip(wire)
        self.assertNotIn("carrier_bridge", unpacked)
        self.assertEqual(unpacked["data_payload"], payload)
        self.assertEqual(
            unpacked["stage_header"]["sha256_8"],
            env["stage_header"]["sha256_8"],
        )

        tampered = wire.replace("clean", "injected")
        with self.assertRaisesRegex(ValueError, "ERR_CHECKSUM_MISMATCH"):
            adapter.unpack_and_strip(tampered)

    def test_happy_path_writes_flight_recorder_and_accepts(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            log_path = Path(tmp) / "flight_recorder.jsonl"
            env, _ = adapter.pack_staged_envelope(
                bridge_id="br-happy",
                sequence_id=1,
                origin_step="track_02_shem",
                destination_step="track_03_synth",
                data_payload={
                    "solder_seal": '<inert_payload verification="solder_applied">ok</inert_payload>',
                    "o_ring_status": "PASS",
                    "fsm_state": "01_RECEIVED",
                },
            )
            pkt = adapter.build_pgmq_packet(env)
            res = adapter.run_fsm_with_repair(pkt, flight_recorder_path=log_path)
            self.assertEqual(res["status"], "CONTRACT_ACCEPTED")
            self.assertEqual(res["route"], "archive")
            self.assertEqual(res["packet"]["pgmq_envelope"]["atu_state"], "VERIFIED")

            lines = log_path.read_text(encoding="utf-8").strip().splitlines()
            self.assertEqual(len(lines), 3)
            last_event = json.loads(lines[-1])
            self.assertEqual(last_event["event_type"], "CONTRACT_ACCEPTED")

    def test_silent_repair_recovers_before_max_retries(self) -> None:
        env, _ = adapter.pack_staged_envelope(
            bridge_id="br-repair",
            sequence_id=1,
            origin_step="track_02_shem",
            destination_step="track_03_synth",
            data_payload={
                "solder_seal": "",
                "o_ring_status": "PASS",
                "fsm_state": "01_RECEIVED",
            },
        )
        pkt = adapter.build_pgmq_packet(env)

        def repair_missing_seal(data: dict, reason: str) -> dict:
            fixed = dict(data)
            if "solder_seal" in reason:
                fixed["solder_seal"] = (
                    '<inert_payload verification="solder_applied">repaired</inert_payload>'
                )
            return fixed

        res = adapter.run_fsm_with_repair(pkt, repair_fn=repair_missing_seal, max_retries=3)
        self.assertEqual(res["status"], "CONTRACT_ACCEPTED")
        self.assertEqual(res["packet"]["staged_envelope"]["data_payload"]["attempt"], 2)

    def test_exhausted_retries_route_to_pgmq_dlq(self) -> None:
        env, _ = adapter.pack_staged_envelope(
            bridge_id="br-dlq",
            sequence_id=1,
            origin_step="track_02_shem",
            destination_step="track_03_synth",
            data_payload={
                "solder_seal": '<inert_payload verification="solder_applied">bad</inert_payload>',
                "o_ring_status": "OPCODE_ORING_STOP",
                "fsm_state": "01_RECEIVED",
            },
        )
        pkt = adapter.build_pgmq_packet(env)
        res = adapter.run_fsm_with_repair(pkt, max_retries=3)
        self.assertEqual(res["status"], "DEAD_LETTER")
        self.assertEqual(res["route"], "pgmq_dlq")
        self.assertEqual(res["packet"]["pgmq_envelope"]["atu_state"], "EXPIRED")


if __name__ == "__main__":
    unittest.main(verbosity=2)
