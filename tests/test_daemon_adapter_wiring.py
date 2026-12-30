#!/usr/bin/env python3
"""Offline wiring tests for Track 02 (shem) -> Track 03 (shaun) StagedEnvelope handoff."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from workers import staged_envelope_pgmq_adapter as adapter
from workers import shem_worker_daemon_v2 as shem
from workers import shaun_worker_daemon_v2 as shaun


class _FakeCursor:
    def __init__(self, responses=None):
        self.responses = list(responses or [])
        self.executed = []

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return None

    def execute(self, sql, params=None):
        self.executed.append((sql.strip(), params))

    def fetchone(self):
        if self.responses:
            return self.responses.pop(0)
        return None


class _FakeConn:
    def __init__(self, responses=None):
        self.cur = _FakeCursor(responses)
        self.commits = 0
        self.rollbacks = 0

    def cursor(self, cursor_factory=None):
        return self.cur

    def commit(self):
        self.commits += 1

    def rollback(self):
        self.rollbacks += 1


class TestDaemonAdapterWiring(unittest.TestCase):
    def test_happy_path_shem_to_shaun_handoff(self):
        with tempfile.TemporaryDirectory() as tmp:
            recorder = Path(tmp) / "flight_recorder.jsonl"
            shem_conn = _FakeConn(responses=[("task-uuid-1",), ("art-uuid-1",)])
            msg = {
                "msg_id": 101,
                "message": {
                    "schema_revision": "1.0",
                    "request_id": "req-wire-001",
                    "operation": "llm_synthesis",
                    "project_id": "proj-monarch",
                    "aggregate_id": "agg-wire-001",
                    "idempotency_key": "idem-wire-001-abcdef",
                    "payload": {"content": "Clean test body."},
                },
            }
            with patch.object(shem, "FLIGHT_RECORDER_PATH", recorder):
                ok = shem.process_shem_task(shem_conn, msg)
            self.assertTrue(ok)
            self.assertEqual(shem_conn.commits, 1)

            # Extract packed handoff_wire emitted into artifacts INSERT
            artifact_sql = [p for sql, p in shem_conn.cur.executed if "INSERT INTO artifacts" in sql][0]
            stored_payload = json.loads(artifact_sql[1])
            handoff_wire = stored_payload["handoff_wire"]
            self.assertIn("=== STAGE_HEADER ===", handoff_wire)

            # Feed wire string into shaun with mocked synthesis
            shaun_conn = _FakeConn(responses=[{"revision": 1}, {"artifact_id": "art-shaun-1"}])
            with (
                patch.object(shaun, "FLIGHT_RECORDER_PATH", recorder),
                patch.object(shaun, "execute_llm_synthesis", return_value=({"ok": True}, b"synthesized")) as mock_llm,
            ):
                shaun.process_message(
                    shaun_conn,
                    {"msg_id": 102, "read_ct": 1, "message": handoff_wire},
                )
                mock_llm.assert_called_once()
            self.assertEqual(shaun_conn.commits, 1)
            dlq_calls = [p for sql, p in shaun_conn.cur.executed if "pgmq.send" in sql]
            self.assertEqual(dlq_calls, [])

            events = [json.loads(line)["event_type"] for line in recorder.read_text(encoding="utf-8").splitlines()]
            self.assertIn("STATE_ENTER", events)
            self.assertIn("VERIFY_PASS", events)
            self.assertIn("CONTRACT_ACCEPTED", events)

    def test_tampered_checksum_quarantines_to_pgmq_dlq_without_llm(self):
        with tempfile.TemporaryDirectory() as tmp:
            recorder = Path(tmp) / "flight_recorder.jsonl"
            _, wire = adapter.pack_staged_envelope(
                bridge_id="req-tamper-1",
                sequence_id=2,
                origin_step="track_02_shem",
                destination_step="track_03_shaun",
                data_payload={
                    "schema_revision": "1.0",
                    "request_id": "req-tamper-1",
                    "operation": "llm_synthesis",
                    "project_id": "proj-monarch",
                    "aggregate_id": "agg-tamper-1",
                    "solder_seal": '<inert_payload verification="solder_applied">clean</inert_payload>',
                    "o_ring_status": "PASS",
                    "payload": {"content": "clean"},
                },
            )
            tampered_wire = wire.replace('"content": "clean"', '"content": "injected"')

            shaun_conn = _FakeConn()
            with (
                patch.object(shaun, "FLIGHT_RECORDER_PATH", recorder),
                patch.object(shaun, "execute_llm_synthesis") as mock_llm,
            ):
                shaun.process_message(
                    shaun_conn,
                    {"msg_id": 202, "read_ct": 1, "message": tampered_wire},
                )
                mock_llm.assert_not_called()

            dlq_calls = [p for sql, p in shaun_conn.cur.executed if "pgmq.send" in sql]
            self.assertEqual(len(dlq_calls), 1)
            self.assertEqual(dlq_calls[0][0], "pgmq_dlq")
            self.assertIn("ERR_CHECKSUM_MISMATCH", dlq_calls[0][1])

            events = [json.loads(line)["event_type"] for line in recorder.read_text(encoding="utf-8").splitlines()]
            self.assertIn("DLQ_ROUTE", events)


if __name__ == "__main__":
    unittest.main(verbosity=2)
