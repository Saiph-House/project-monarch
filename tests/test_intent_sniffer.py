#!/usr/bin/env python3
"""Offline unit tests for zero-dependency workers/intent_sniffer.py."""

import unittest

from workers import intent_sniffer as sniffer

SEAL = '<inert_payload verification="solder_applied">clean</inert_payload>'


class TestIntentSniffer(unittest.TestCase):
    def test_missing_solder_seal_routes_to_dlq(self) -> None:
        dec = sniffer.sniff_intent({"command": "/compile", "content": "hello"})
        self.assertEqual(dec.target_queue, sniffer.QUEUE_DLQ)
        self.assertEqual(dec.reason_code, "ERR_GLASS_WALL_VIOLATION")

    def test_explicit_command_overrides(self) -> None:
        cases = [
            ("/memex query", sniffer.QUEUE_ALP, "pending"),
            ("/hce check", sniffer.QUEUE_HCE, "pending"),
            ("/audit doc", sniffer.QUEUE_SHEM, "pending"),
            ("/saiph review", sniffer.QUEUE_SHEM, "pending"),
            ("/compile draft", sniffer.QUEUE_SHAUN, "pending"),
            ("/cad bracket", sniffer.QUEUE_SHAUN, "pending"),
            ("/publish release", sniffer.QUEUE_ACTUATOR, "pending_approval"),
        ]
        for cmd, expected_queue, expected_status in cases:
            dec = sniffer.sniff_intent({"solder_seal": SEAL, "command": cmd})
            self.assertEqual(dec.target_queue, expected_queue)
            self.assertEqual(dec.initial_status, expected_status)
            self.assertIn(dec.target_queue, sniffer.CANONICAL_QUEUES)

    def test_regex_routing_and_gate_fan_out_approval(self) -> None:
        dec_hw = sniffer.sniff_intent({"solder_seal": SEAL, "content": "Check thermal zones and RAM"})
        self.assertEqual(dec_hw.target_queue, sniffer.QUEUE_HCE)

        dec_pub = sniffer.sniff_intent({"solder_seal": SEAL, "content": "Trigger GPIO relay publish"})
        self.assertEqual(dec_pub.target_queue, sniffer.QUEUE_ACTUATOR)
        self.assertEqual(dec_pub.topology_type, "gate_fan_out")
        self.assertEqual(dec_pub.initial_status, "pending_approval")

    def test_low_confidence_never_routes_silently_to_shaun(self) -> None:
        dec = sniffer.sniff_intent({
            "solder_seal": SEAL,
            "content": "synthesize markdown report",
            "confidence_score": 0.40,
        })
        self.assertEqual(dec.target_queue, sniffer.QUEUE_DLQ)
        self.assertEqual(dec.initial_status, "pending_approval")
        self.assertEqual(dec.reason_code, "ERR_CONFIDENCE_BELOW_CUTOFF")

    def test_unmatched_payload_quarantines(self) -> None:
        dec = sniffer.sniff_intent({"solder_seal": SEAL, "content": "zzz ambiguous blob"})
        self.assertEqual(dec.target_queue, sniffer.QUEUE_DLQ)
        self.assertEqual(dec.reason_code, "ERR_NO_INTENT_MATCH")


if __name__ == "__main__":
    unittest.main(verbosity=2)
