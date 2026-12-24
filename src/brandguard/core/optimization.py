from __future__ import annotations

import shutil
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from sqlalchemy import delete
from sqlalchemy.orm import Session

from brandguard.storage.models import NetworkCache, CrawlResult


class ProfileTimer:
    def __enter__(self) -> "ProfileTimer":
        self.started = time.perf_counter()
        return self

    def __exit__(self, exc_type, exc_value, traceback) -> None:
        self.elapsed_seconds = time.perf_counter() - self.started


def chunks(items: list, size: int):
    for start in range(0, len(items), size):
        yield items[start:start + size]


def cleanup_cache(session: Session, ttl_seconds: int) -> int:
    cutoff = (datetime.now(timezone.utc) - timedelta(seconds=ttl_seconds)).replace(tzinfo=None)
    rows = session.execute(
        delete(NetworkCache).where(
            NetworkCache.checked_at.is_not(None),
            NetworkCache.checked_at < cutoff,
        )
    )
    session.commit()
    return max(0, rows.rowcount or 0)


def prune_snapshot_directories(root: Path, retention_days: int) -> int:
    if not root.exists():
        return 0
    cutoff = datetime.now().timestamp() - retention_days * 86400
    removed = 0
    for path in sorted(root.rglob("*"), key=lambda item: len(item.parts), reverse=True):
        if path.is_dir() and path.stat().st_mtime < cutoff:
            shutil.rmtree(path)
            removed += 1
    return removed
