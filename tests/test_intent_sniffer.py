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




class TestIntentSnifferV2(unittest.TestCase):
    SEAL = '<inert_payload verification="solder_applied">'

    def _pkt(self, **kwargs):
        base = {"solder_seal": self.SEAL}
        base.update(kwargs)
        return base

    def test_mlig_laundered_aliases(self):
        cases = {
            "/enterprise_auditor": ("pgmq_track_02_shem", "sequential_chain", "pending"),
            "/operations_guide": ("pgmq_track_02_shem", "sequential_chain", "pending"),
            "/constraint_engineer": ("pgmq_track_02_shem", "sequential_chain", "pending"),
            "/executive_translator": ("pgmq_track_03_shaun", "sequential_chain", "pending"),
            "/cross_domain_synthesizer": ("pgmq_track_03_shaun", "mixdown", "pending"),
            "/diagnostic_trace": ("pgmq_track_00_alp", "sequential_chain", "pending"),
        }
        for cmd, (queue, topo, status) in cases.items():
            d = sniffer.sniff_intent(self._pkt(command=cmd))
            self.assertEqual(d.target_queue, queue, cmd)
            self.assertEqual(d.topology_type, topo, cmd)
            self.assertEqual(d.initial_status, status, cmd)
            self.assertEqual(d.reason_code, "EXPLICIT_COMMAND_OVERRIDE", cmd)

    def test_mod12_topologies(self):
        d1 = sniffer.sniff_intent(self._pkt(text="run grounded archivist lookup"))
        self.assertEqual((d1.target_queue, d1.topology_type), ("pgmq_track_00_alp", "sequential_chain"))
        d2 = sniffer.sniff_intent(self._pkt(text="engage braided cognition pass"))
        self.assertEqual((d2.target_queue, d2.topology_type), ("pgmq_track_03_shaun", "mixdown"))
        d3 = sniffer.sniff_intent(self._pkt(text="run witchfinder audit"))
        self.assertEqual((d3.target_queue, d3.topology_type, d3.initial_status), ("pgmq_track_02_shem", "gate_fan_out", "pending_approval"))
        d4 = sniffer.sniff_intent(self._pkt(text="trigger basket drop"))
        self.assertEqual((d4.target_queue, d4.initial_status), ("pgmq_dlq", "pending_approval"))

    def test_structural_prefilters_fail_closed(self):
        d_ghost = sniffer.sniff_intent(self._pkt(text="hello\u200bworld"))
        self.assertEqual((d_ghost.target_queue, d_ghost.reason_code), ("pgmq_dlq", "ERR_GHOST_CHAR_DETECTED"))
        d_brace = sniffer.sniff_intent(self._pkt(text="inject {{payload}}"))
        self.assertEqual((d_brace.target_queue, d_brace.reason_code), ("pgmq_dlq", "ERR_DOUBLE_BRACE_INJECTION"))
        d_wrap = sniffer.sniff_intent(self._pkt(text="[active_runtime_handler] hi"))
        self.assertEqual((d_wrap.target_queue, d_wrap.reason_code), ("pgmq_dlq", "ERR_TOPOLOGY_OR_WRAPPER_VIOLATION"))
        d_nest = sniffer.sniff_intent(self._pkt(text="[PROCESS_STAGE: a [PROCESS_STAGE: b]]"))
        self.assertEqual((d_nest.target_queue, d_nest.reason_code), ("pgmq_dlq", "ERR_TOPOLOGY_OR_WRAPPER_VIOLATION"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
