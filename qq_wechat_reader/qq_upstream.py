"""Independent QQ upstream: keep the readable NTQQ snapshot fresh.

The decrypt/snapshot work is the existing ``qq_digest.refresh.refresh_database``
routine.  This adapter only runs it on a loop for the independent reader; it
never starts the QQ Digest application and never writes the QQ Digest archive.
"""
from __future__ import annotations

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import threading
import time
from typing import Any

from .ntqq_sqlite import ntqq_pending_byte
from .pipeline_lock import pipeline_lock


def qq_sources(settings: dict) -> list[dict]:
    return [item for item in settings.get("sources", []) if item.get("kind") == "qq"]


def status_path(settings: dict) -> Path:
    if settings.get("qq_upstream_status_path"):
        return Path(settings["qq_upstream_status_path"])
    return Path(settings["store_path"]).with_name("qq-upstream-status.json")


def _refresh_source(source: dict, snapshot_root: Path, cache_owner: Path):
    from qq_digest.refresh import refresh_database

    with ntqq_pending_byte():
        return refresh_database(
            qq_number=source["account_id"], output_dir=source["db_dir"],
            snapshot_root=snapshot_root, cache_owner=cache_owner,
        )


def _summary(source: dict, result: Any) -> dict:
    return {
        "source_id": source.get("source_id") or f"qq:{source['account_id']}",
        "success": bool(result.success),
        "files_decrypted": int(result.files_decrypted),
        "files_failed": int(result.files_failed),
        "duration_seconds": round(float(result.duration_seconds), 1),
        "message": str(result.message),
        "errors": [str(item) for item in list(result.errors)[:5]],
    }


def _failed_summary(source: dict, exc: Exception) -> dict:
    return {
        "source_id": source.get("source_id") or f"qq:{source['account_id']}",
        "success": False, "files_decrypted": 0, "files_failed": 0,
        "duration_seconds": 0.0, "message": type(exc).__name__,
        "errors": [str(exc)[:300]],
    }


def _read_status(path: Path) -> dict:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return value if isinstance(value, dict) else {}


def _write_status(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    os.replace(temporary, path)


def run_qq_upstream(settings: dict, *, once: bool = False,
                    stop_event: threading.Event | None = None) -> list[dict]:
    """Refresh each configured QQ snapshot repeatedly until stopped."""
    sources = qq_sources(settings)
    if not sources:
        raise ValueError("没有配置 QQ 来源")
    status = status_path(settings)
    data_dir = status.parent
    snapshot_root = Path(settings.get("qq_upstream_snapshot_dir")
                         or data_dir / "qq-upstream-snapshots")
    interval = max(15, int(settings.get("qq_upstream_interval_seconds", 120)))
    previous = _read_status(status)
    last_success = previous.get("last_success_at")
    stop_event = stop_event or threading.Event()
    cycles = 0
    summaries: list[dict] = []
    while not stop_event.is_set():
        cycle_started = time.monotonic()
        started = datetime.now(timezone.utc)
        summaries = []
        with pipeline_lock(settings):
            for source in sources:
                try:
                    result = _refresh_source(source, snapshot_root, data_dir)
                    summaries.append(_summary(source, result))
                except Exception as exc:  # isolate one source/cycle from the others
                    summaries.append(_failed_summary(source, exc))
        ok = all(item["success"] for item in summaries)
        now = datetime.now(timezone.utc)
        if ok:
            last_success = now.isoformat()
        _write_status(status, {
            "state": "running" if ok else "error",
            "updated_at": now.isoformat(),
            "last_success_at": last_success,
            "started_at": started.isoformat(),
            "pid": os.getpid(),
            "interval_seconds": interval,
            "sources": summaries,
        })
        cycles += 1
        remaining = max(0.0, interval - (time.monotonic() - cycle_started))
        if once or stop_event.wait(remaining):
            break
    return summaries
