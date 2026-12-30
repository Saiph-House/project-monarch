#!/usr/bin/env python3
"""Offline unit tests for workers/hopper_watcher.py."""

import tempfile
import unittest
from pathlib import Path

from workers import hopper_watcher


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
        return self.responses.pop(0) if self.responses else None


class _FakeConn:
    def __init__(self, responses=None):
        self.cursor_obj = _FakeCursor(responses)
        self.commits = 0

    def cursor(self, **_kwargs):
        return self.cursor_obj

    def commit(self):
        self.commits += 1


class TestHopperWatcher(unittest.TestCase):
    def test_enforces_30s_stability_freeze(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            sample = Path(tmp) / "episode_035.m4a"
            sample.write_bytes(b"ftypM4A_initial")
            now = [100.0]
            tracker = hopper_watcher.StabilityTracker(stability_seconds=30.0, clock=lambda: now[0])

            self.assertIsNone(tracker.observe(sample))
            now[0] = 115.0
            self.assertIsNone(tracker.observe(sample))

            # Mutation resets timer
            sample.write_bytes(b"ftypM4A_initial_more")
            now[0] = 120.0
            self.assertIsNone(tracker.observe(sample))
            now[0] = 149.0
            self.assertIsNone(tracker.observe(sample))

            now[0] = 150.0
            locked = tracker.observe(sample)
            self.assertIsNotNone(locked)
            self.assertEqual(locked["filename"], "episode_035.m4a")
            self.assertEqual(
                locked["guid"],
                hopper_watcher.compute_deterministic_guid(sample, locked["sha256"]),
            )

    def test_enqueues_once_idempotently(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            note = tmp_path / "draft_dispatch.md"
            note.write_text("# Dispatch\n\nBody.\n", encoding="utf-8")

            now = [0.0]
            tracker = hopper_watcher.StabilityTracker(stability_seconds=30.0, clock=lambda: now[0])
            conn = _FakeConn([{"work_item_id": "11111111-1111-1111-1111-111111111111"}])

            self.assertEqual(hopper_watcher.poll_incoming_directory(tmp_path, tracker, conn=conn), [])
            now[0] = 31.0
            locked = hopper_watcher.poll_incoming_directory(tmp_path, tracker, conn=conn)
            self.assertEqual(len(locked), 1)
            self.assertEqual(conn.commits, 1)
            self.assertIn("monarch_enqueue_work", conn.cursor_obj.executed[0][0])

            now[0] = 60.0
            self.assertEqual(hopper_watcher.poll_incoming_directory(tmp_path, tracker, conn=conn), [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
