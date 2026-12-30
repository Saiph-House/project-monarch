#!/usr/bin/env python3
"""
Project Monarch: Wake-Mux / The Hopper Filesystem Watcher
Spec: TS-WAKEMUX-2026-V1 (ISO-01, CLM-03)

Enforces a 30-second SHA-256 and byte-size stability freeze before locking
a file and dispatching it to PostgreSQL monarch_enqueue_work().
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import signal
import sys
import time
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

try:
    import psycopg2
    from psycopg2.extras import RealDictCursor
    HAS_PSYCOPG2 = True
except ImportError:
    psycopg2 = None
    RealDictCursor = None
    HAS_PSYCOPG2 = False

WATCHER_ID = "hopper_watcher_v1"
DEFAULT_WATCH_DIR = os.environ.get("MONARCH_INCOMING_DIR", "/incoming")
STABILITY_FREEZE_SECONDS = int(os.environ.get("MONARCH_STABILITY_FREEZE_SECONDS", "30"))
POLL_INTERVAL_SECONDS = int(os.environ.get("MONARCH_WATCH_POLL_SECONDS", "5"))
OPERATOR_OWNER = os.environ.get("MONARCH_OPERATOR_OWNER", "jameshood118")
HANDLING_CLASSIFICATION = os.environ.get("MONARCH_HANDLING_CLASSIFICATION", "local_only")
SUPPORTED_EXTENSIONS = (".m4a", ".mp3", ".wav", ".mp4", ".md", ".txt", ".json")

logging.basicConfig(
    level=logging.INFO,
    format=f"%(asctime)s [{WATCHER_ID}] %(levelname)s: %(message)s",
)
logger = logging.getLogger(WATCHER_ID)

_RUNNING = True


def _handle_shutdown(signum: int, _frame: Any) -> None:
    global _RUNNING
    logger.info("Shutdown signal (%s) received. Completing current poll.", signum)
    _RUNNING = False


signal.signal(signal.SIGINT, _handle_shutdown)
signal.signal(signal.SIGTERM, _handle_shutdown)


@dataclass
class FileCandidateState:
    size_bytes: int
    sha256: str
    first_seen_monotonic: float
    last_seen_monotonic: float
    enqueued: bool = False
    work_item_id: Optional[str] = None


def compute_file_fingerprint(file_path: Path, chunk_size: int = 65536) -> Tuple[int, str]:
    stat_result = file_path.stat()
    digest = hashlib.sha256()
    with file_path.open("rb") as fh:
        while True:
            chunk = fh.read(chunk_size)
            if not chunk:
                break
            digest.update(chunk)
    return stat_result.st_size, digest.hexdigest()


def compute_deterministic_guid(file_path: Path, sha256_hex: str) -> str:
    seed = f"saiph-house:hopper:{file_path.name}:{sha256_hex}"
    return str(uuid.uuid5(uuid.NAMESPACE_URL, seed))


def extract_audio_duration_seconds(file_path: Path) -> Optional[float]:
    if file_path.suffix.lower() not in (".m4a", ".mp3", ".wav", ".mp4"):
        return None
    try:
        from mutagen import File as MutagenFile  # type: ignore

        audio = MutagenFile(str(file_path))
        if audio is not None and getattr(audio, "info", None) is not None:
            length = getattr(audio.info, "length", None)
            if isinstance(length, (int, float)) and length > 0:
                return round(float(length), 3)
    except Exception:
        return None
    return None


class StabilityTracker:
    """Requires identical size_bytes and sha256 for >= stability_seconds."""

    def __init__(
        self,
        stability_seconds: float = STABILITY_FREEZE_SECONDS,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.stability_seconds = stability_seconds
        self.clock = clock
        self._candidates: Dict[str, FileCandidateState] = {}

    def observe(self, file_path: Path) -> Optional[Dict[str, Any]]:
        key = str(file_path.resolve())
        now = self.clock()
        size_bytes, sha256_hex = compute_file_fingerprint(file_path)

        prev = self._candidates.get(key)
        if prev is None:
            self._candidates[key] = FileCandidateState(
                size_bytes=size_bytes,
                sha256=sha256_hex,
                first_seen_monotonic=now,
                last_seen_monotonic=now,
            )
            return None

        if prev.enqueued and prev.size_bytes == size_bytes and prev.sha256 == sha256_hex:
            return None

        if prev.size_bytes != size_bytes or prev.sha256 != sha256_hex:
            self._candidates[key] = FileCandidateState(
                size_bytes=size_bytes,
                sha256=sha256_hex,
                first_seen_monotonic=now,
                last_seen_monotonic=now,
            )
            return None

        prev.last_seen_monotonic = now
        elapsed = now - prev.first_seen_monotonic
        if elapsed < self.stability_seconds:
            return None

        return {
            "path": str(file_path),
            "filename": file_path.name,
            "extension": file_path.suffix.lower(),
            "size_bytes": size_bytes,
            "sha256": sha256_hex,
            "guid": compute_deterministic_guid(file_path, sha256_hex),
            "duration_seconds": extract_audio_duration_seconds(file_path),
            "stability_elapsed_seconds": round(elapsed, 3),
        }

    def mark_enqueued(self, file_path: Path, work_item_id: str) -> None:
        key = str(file_path.resolve())
        if key in self._candidates:
            self._candidates[key].enqueued = True
            self._candidates[key].work_item_id = work_item_id


def build_work_item_args(descriptor: Dict[str, Any]) -> Tuple[Any, ...]:
    ext = descriptor["extension"]
    is_audio = ext in (".m4a", ".mp3", ".wav", ".mp4")
    requested_output = "audio_stem_manifest" if is_audio else "gold_master_markdown"
    capabilities = {
        "track": "02_shem",
        "task_type": "shem_qa_solder",
        "clearance": "local_only",
        "media_kind": "audio" if is_audio else "text",
    }
    source_records = {
        "guid": descriptor["guid"],
        "filename": descriptor["filename"],
        "path": descriptor["path"],
        "size_bytes": descriptor["size_bytes"],
        "sha256": descriptor["sha256"],
        "duration_seconds": descriptor["duration_seconds"],
    }
    constraints = {
        "stability_freeze_seconds": STABILITY_FREEZE_SECONDS,
        "stability_elapsed_seconds": descriptor["stability_elapsed_seconds"],
        "watcher_id": WATCHER_ID,
    }
    objective = f"Ingest stable hopper drop: {descriptor['filename']}"
    return (
        objective,
        requested_output,
        HANDLING_CLASSIFICATION,
        json.dumps(capabilities),
        OPERATOR_OWNER,
        json.dumps(source_records),
        json.dumps(constraints),
    )


def enqueue_stable_file(conn: Any, descriptor: Dict[str, Any]) -> str:
    args = build_work_item_args(descriptor)
    cur_kwargs = {"cursor_factory": RealDictCursor} if RealDictCursor is not None else {}
    with conn.cursor(**cur_kwargs) as cur:
        cur.execute(
            """
            SELECT monarch_enqueue_work(
                %s, %s, %s, %s::jsonb, %s, %s::jsonb, %s::jsonb
            ) AS work_item_id;
            """,
            args,
        )
        row = cur.fetchone()
    conn.commit()
    work_item_id = str(row["work_item_id"]) if row and row.get("work_item_id") else ""
    if not work_item_id:
        raise RuntimeError("monarch_enqueue_work() returned empty work_item_id.")
    return work_item_id


def poll_incoming_directory(
    watch_dir: Path,
    tracker: StabilityTracker,
    conn: Optional[Any] = None,
) -> List[Dict[str, Any]]:
    if not watch_dir.exists() or not watch_dir.is_dir():
        logger.warning("Watch directory does not exist: %s", watch_dir)
        return []

    locked_items: List[Dict[str, Any]] = []
    candidates = sorted(
        p for p in watch_dir.rglob("*")
        if p.is_file() and p.suffix.lower() in SUPPORTED_EXTENSIONS
    )

    for file_path in candidates:
        descriptor = tracker.observe(file_path)
        if descriptor is None:
            continue
        if conn is not None:
            work_item_id = enqueue_stable_file(conn, descriptor)
            descriptor["work_item_id"] = work_item_id
            tracker.mark_enqueued(file_path, work_item_id)
        else:
            tracker.mark_enqueued(file_path, descriptor["guid"])
        locked_items.append(descriptor)

    return locked_items


def start_watcher_loop(watch_dir: Path, db_connection_string: str) -> None:
    if not HAS_PSYCOPG2:
        logger.critical("psycopg2 is required to run hopper_watcher live.")
        sys.exit(1)
    logger.info(
        "Starting %s on %s (freeze=%ss, poll=%ss)...",
        WATCHER_ID,
        watch_dir,
        STABILITY_FREEZE_SECONDS,
        POLL_INTERVAL_SECONDS,
    )
    tracker = StabilityTracker(stability_seconds=STABILITY_FREEZE_SECONDS)
    conn = psycopg2.connect(db_connection_string)
    try:
        while _RUNNING:
            try:
                poll_incoming_directory(watch_dir, tracker, conn=conn)
            except psycopg2.Error as db_err:
                logger.error("Database error during watcher poll: %s", db_err)
                if not conn.closed:
                    conn.rollback()
            time.sleep(POLL_INTERVAL_SECONDS)
    finally:
        if not conn.closed:
            conn.close()


if __name__ == "__main__":
    target_dir = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(DEFAULT_WATCH_DIR)
    dsn = os.environ.get(
        "MONARCH_DB_DSN",
        "dbname=monarch user=postgres host=127.0.0.1 port=5432",
    )
    if len(sys.argv) > 2:
        dsn = sys.argv[2]
    start_watcher_loop(target_dir, dsn)
