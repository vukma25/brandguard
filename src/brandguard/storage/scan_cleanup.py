from __future__ import annotations

import shutil
from pathlib import Path

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from brandguard.storage.models import (
    CrawlResult,
    Domain,
    NetworkCache,
    NetworkCheck,
    ProcessingError,
    RiskAssessment,
    Scan,
    SimilarityResult,
)


def delete_scan_data(
    session: Session,
    scan_id: int,
    snapshot_root: Path,
    report_dir: Path,
    allow_running: bool = False,
) -> dict:
    scan = session.get(Scan, scan_id)
    if scan is None:
        raise ValueError(f"Scan not found: {scan_id}")
    if scan.status == "running" and not allow_running:
        raise ValueError(
            f"Scan {scan_id} is marked running; stop it first or use --force-running "
            "after confirming no scan process is active"
        )

    snapshot_path = snapshot_root / str(scan_id)
    if snapshot_path.is_symlink():
        raise ValueError(f"Refusing to remove snapshot symlink: {snapshot_path}")

    candidate_domains = set(
        session.execute(
            select(Domain.candidate_domain).where(Domain.scan_id == scan_id)
        ).scalars()
    )
    child_models = (
        ("network_checks", NetworkCheck),
        ("crawl_results", CrawlResult),
        ("similarity_results", SimilarityResult),
        ("risk_assessments", RiskAssessment),
        ("processing_errors", ProcessingError),
        ("domains", Domain),
    )
    rows_deleted: dict[str, int] = {}
    for table_name, model in child_models:
        result = session.execute(delete(model).where(model.scan_id == scan_id))
        rows_deleted[table_name] = max(result.rowcount or 0, 0)

    rows_deleted["network_cache"] = 0
    for domain in candidate_domains:
        still_referenced = session.execute(
            select(Domain.id).where(Domain.candidate_domain == domain).limit(1)
        ).first()
        if still_referenced is None:
            result = session.execute(
                delete(NetworkCache).where(NetworkCache.domain == domain)
            )
            rows_deleted["network_cache"] += max(result.rowcount or 0, 0)

    session.delete(scan)
    session.commit()

    files_removed = 0
    cleanup_errors: list[str] = []
    report_paths = [
        report_dir / f"brandguard_scan_{scan_id}.{extension}"
        for extension in ("json", "csv", "html")
    ]
    for path in (snapshot_path, *report_paths):
        try:
            if path.is_symlink():
                path.unlink()
            elif path.is_dir():
                shutil.rmtree(path)
            elif path.exists():
                path.unlink()
            else:
                continue
            files_removed += 1
        except OSError as exc:
            cleanup_errors.append(f"{path}: {type(exc).__name__}: {exc}")

    return {
        "scan_id": scan_id,
        "rows_deleted": rows_deleted,
        "files_removed": files_removed,
        "cleanup_errors": cleanup_errors,
    }
