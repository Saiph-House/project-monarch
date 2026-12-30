#!/usr/bin/env python3
"""Project Monarch: Track 01 HCE Worker Daemon v2 (pgmq_track_01_hce).

Read-only thermal/RAM hardware monitor (78.0 C load-shed / 85.0 C core-park).
"""

import logging
import os
import signal
import time
from pathlib import Path
from typing import Any, Dict, Optional

import psycopg2
from psycopg2.extras import RealDictCursor

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(name)s] %(levelname)s: %(message)s")
logger = logging.getLogger("hce_worker_v2")

DB_DSN = os.getenv("MONARCH_DB_DSN", "dbname=monarch user=postgres host=127.0.0.1 port=5432")
QUEUE_NAME = os.getenv("PGMQ_QUEUE", "pgmq_track_01_hce")
DLQ_NAME = os.getenv("PGMQ_DLQ", "pgmq_dlq")
WORKER_ID = os.getenv("WORKER_ID", f"hce-worker-v2-{os.getpid()}")
VT_VISIBILITY_TIMEOUT_SEC = int(os.getenv("VISIBILITY_TIMEOUT_SEC", "300"))
POLL_INTERVAL_SEC = float(os.getenv("POLL_INTERVAL_SEC", "1.0"))
LOAD_SHED_TEMP_C = float(os.getenv("HCE_LOAD_SHED_TEMP_C", "78.0"))
CORE_PARK_TEMP_C = float(os.getenv("HCE_CORE_PARK_TEMP_C", "85.0"))

_RUNNING = True


def _handle_shutdown(signum: int, _frame: Any) -> None:
    global _RUNNING
    logger.info("Shutdown signal (%s) received. Stopping HCE worker.", signum)
    _RUNNING = False


signal.signal(signal.SIGINT, _handle_shutdown)
signal.signal(signal.SIGTERM, _handle_shutdown)


def read_max_thermal_c() -> Optional[float]:
    temps = []
    for path in Path("/sys/class/thermal").glob("thermal_zone*/temp"):
        try:
            raw = path.read_text(encoding="utf-8").strip()
            temps.append(float(raw) / 1000.0)
        except OSError:
            continue
    return max(temps) if temps else None


def read_mem_available_mb() -> Optional[float]:
    meminfo = Path("/proc/meminfo")
    if not meminfo.is_file():
        return None
    for line in meminfo.read_text(encoding="utf-8").splitlines():
        if line.startswith("MemAvailable:"):
            parts = line.split()
            if len(parts) >= 2:
                return round(float(parts[1]) / 1024.0, 2)
    return None


def sample_hardware_state() -> Dict[str, Any]:
    max_temp = read_max_thermal_c()
    mem_mb = read_mem_available_mb()
    action = "nominal"
    if max_temp is not None:
        if max_temp >= CORE_PARK_TEMP_C:
            action = "core_park"
        elif max_temp >= LOAD_SHED_TEMP_C:
            action = "load_shed_track_03"
    return {
        "worker_id": WORKER_ID,
        "queue": QUEUE_NAME,
        "max_temp_c": max_temp,
        "mem_available_mb": mem_mb,
        "action": action,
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
                state = sample_hardware_state()
                cur.execute("SELECT pgmq.archive(%s, %s);", (QUEUE_NAME, msg_id))
                conn.commit()
                logger.info("Archived msg_id=%s action=%s temp=%s", msg_id, state["action"], state["max_temp_c"])
    finally:
        conn.close()


if __name__ == "__main__":
    run_loop()
