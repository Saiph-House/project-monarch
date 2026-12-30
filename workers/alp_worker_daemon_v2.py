#!/usr/bin/env python3
"""Project Monarch: Track 00 ALP Worker Daemon v2 (pgmq_track_00_alp).

Read-only local context retrieval worker (SQLite + captains_log_index.json).
"""

import json
import logging
import os
import signal
import time
from pathlib import Path
from typing import Any, Dict

import psycopg2
from psycopg2.extras import RealDictCursor

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(name)s] %(levelname)s: %(message)s")
logger = logging.getLogger("alp_worker_v2")

DB_DSN = os.getenv("MONARCH_DB_DSN", "dbname=monarch user=postgres host=127.0.0.1 port=5432")
QUEUE_NAME = os.getenv("PGMQ_QUEUE", "pgmq_track_00_alp")
DLQ_NAME = os.getenv("PGMQ_DLQ", "pgmq_dlq")
WORKER_ID = os.getenv("WORKER_ID", f"alp-worker-v2-{os.getpid()}")
VT_VISIBILITY_TIMEOUT_SEC = int(os.getenv("VISIBILITY_TIMEOUT_SEC", "300"))
POLL_INTERVAL_SEC = float(os.getenv("POLL_INTERVAL_SEC", "1.0"))
CAPTAINS_LOG_INDEX_PATH = Path(os.getenv("CAPTAINS_LOG_INDEX_PATH", "/opt/monarch/data/captains_log_index.json"))

_RUNNING = True


def _handle_shutdown(signum: int, _frame: Any) -> None:
    global _RUNNING
    logger.info("Shutdown signal (%s) received. Stopping ALP worker.", signum)
    _RUNNING = False


signal.signal(signal.SIGINT, _handle_shutdown)
signal.signal(signal.SIGTERM, _handle_shutdown)


def lookup_context_metadata(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Read-only index lookup; never mutates source logs or exposes raw dumps."""
    index_exists = CAPTAINS_LOG_INDEX_PATH.is_file()
    shard_count = 0
    if index_exists:
        data = json.loads(CAPTAINS_LOG_INDEX_PATH.read_text(encoding="utf-8"))
        shard_count = len(data.get("shard_map", []))
    return {
        "worker_id": WORKER_ID,
        "queue": QUEUE_NAME,
        "query": payload.get("query", ""),
        "index_present": index_exists,
        "shard_count": shard_count,
    }


def run_loop() -> None:
    logger.info("Starting %s polling %s (vt=%ss)", WORKER_ID, QUEUE_NAME, VT_VISIBILITY_TIMEOUT_SEC)
    conn = psycopg2.connect(DB_DSN)
    conn.autocommit = False
    try:
        while _RUNNING:
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                cur.execute(
                    "SELECT * FROM pgmq.read(%s, %s, %s);",
                    (QUEUE_NAME, VT_VISIBILITY_TIMEOUT_SEC, 1),
                )
                row = cur.fetchone()
                if not row:
                    conn.rollback()
                    time.sleep(POLL_INTERVAL_SEC)
                    continue
                msg_id = row["msg_id"]
                result = lookup_context_metadata(row.get("message") or {})
                cur.execute("SELECT pgmq.archive(%s, %s);", (QUEUE_NAME, msg_id))
                conn.commit()
                logger.info("Archived msg_id=%s shards=%s", msg_id, result["shard_count"])
    finally:
        conn.close()


if __name__ == "__main__":
    run_loop()
