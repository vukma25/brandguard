from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
import uuid
from contextlib import asynccontextmanager
from concurrent.futures import Future, ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Literal
from urllib.parse import urlsplit

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select

from brandguard.core.config import load_config
from brandguard.core.progress import PROGRESS_PREFIX
from brandguard.discovery.domain_normalizer import normalize_domain
from brandguard.reports.csv_report import write_csv_report
from brandguard.reports.html_report import write_html_report
from brandguard.reports.json_report import write_json_report
from brandguard.reports.narrative_report import (
    build_candidate_narrative,
    build_narrative_report,
)
from brandguard.reports.report_builder import ReportBuilder
from brandguard.storage.database import get_session_factory
from brandguard.storage.models import (
    CrawlResult as CrawlResultModel,
    DatasetLabel,
    Domain,
    Scan,
)

STATIC_DIR = Path(__file__).with_name("static")


def _scan_working_directory(
    config_path: Path | None,
    whitelist_path: Path,
) -> Path:
    current_directory = Path.cwd().resolve()
    if (
        whitelist_path.is_absolute()
        or (current_directory / whitelist_path).is_file()
    ):
        return current_directory

    candidates = (
        config_path.parents if config_path is not None else STATIC_DIR.parents
    )
    for candidate in candidates:
        if (candidate / whitelist_path).is_file():
            return candidate
    return current_directory


def _resolve_config_path(path: Path, base_directory: Path) -> Path:
    return (path if path.is_absolute() else base_directory / path).resolve()


class ScanRequest(BaseModel):
    domain: str = Field(min_length=1, max_length=253)
    max_candidates: int = Field(default=20, ge=1, le=1000)
    firecrawl_mode: Literal["self-hosted", "cloud"] = "cloud"
    refresh: bool = False

    @field_validator("domain")
    @classmethod
    def clean_domain(cls, value: str) -> str:
        return normalize_domain(value)


class PhishingConfirmationRequest(BaseModel):
    domain: str = Field(min_length=1, max_length=253)

    @field_validator("domain")
    @classmethod
    def clean_domain(cls, value: str) -> str:
        return normalize_domain(value)


class ScanJob:
    def __init__(self, domain: str) -> None:
        self.id = str(uuid.uuid4())
        self.domain = domain
        self.created_at = datetime.now(timezone.utc).isoformat()
        self.future: Future[subprocess.CompletedProcess[str]] | None = None
        self.progress: dict[str, Any] = {
            "stage": "queued",
            "message": "Scan đang chờ worker",
            "state": "queued",
        }
        self._progress_lock = threading.Lock()

    def update_progress(self, event: dict[str, Any]) -> None:
        with self._progress_lock:
            self.progress = {
                **event,
                "updated_at": datetime.now(timezone.utc).isoformat(),
            }

    def to_dict(self, include_output: bool = False) -> dict:
        with self._progress_lock:
            progress = dict(self.progress)
        result = {
            "id": self.id,
            "domain": self.domain,
            "created_at": self.created_at,
            "status": "running",
            "progress": progress,
        }
        if self.future is not None and self.future.done():
            try:
                completed = self.future.result()
            except Exception as exc:
                result.update(status="failed", error=f"{type(exc).__name__}: {exc}")
                progress.update(
                    stage="failed",
                    message=f"Scan process dừng do lỗi: {type(exc).__name__}: {exc}",
                    state="failed",
                )
            else:
                result.update(
                    status="completed" if completed.returncode == 0 else "failed",
                    return_code=completed.returncode,
                )
                if completed.returncode != 0 and progress.get("state") != "failed":
                    progress.update(
                        stage="failed",
                        message=f"Scan process đã dừng với exit code {completed.returncode}",
                        state="failed",
                    )
                if include_output:
                    result["output"] = (
                        (completed.stdout or "") + "\n" + (completed.stderr or "")
                    )[-8000:]
            result["progress"] = progress
        return result


def _run_scan_process(
    command: list[str],
    cwd: Path,
    environment: dict[str, str],
    on_progress: Callable[[dict[str, Any]], None],
) -> subprocess.CompletedProcess[str]:
    output: list[str] = []
    with subprocess.Popen(
        command,
        cwd=cwd,
        env=environment,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
        bufsize=1,
    ) as process:
        if process.stdout is None:
            raise RuntimeError("Scan process output stream was not created")
        for line in process.stdout:
            if line.startswith(PROGRESS_PREFIX):
                try:
                    event = json.loads(line[len(PROGRESS_PREFIX):])
                except json.JSONDecodeError:
                    output.append(line)
                    continue
                if isinstance(event, dict) and isinstance(event.get("stage"), str):
                    on_progress(event)
                    continue
            output.append(line)
        return_code = process.wait()
    return subprocess.CompletedProcess(
        command,
        return_code,
        stdout="".join(output),
        stderr="",
    )


def create_app(config_path: Path | None = None) -> FastAPI:
    resolved_config_path = config_path.resolve() if config_path else None
    brand_config = load_config(resolved_config_path)
    scan_working_directory = _scan_working_directory(
        resolved_config_path,
        brand_config.whitelist.file,
    )
    brand_config.app.output_dir = _resolve_config_path(
        brand_config.app.output_dir, scan_working_directory
    )
    brand_config.app.data_dir = _resolve_config_path(
        brand_config.app.data_dir, scan_working_directory
    )
    brand_config.app.database = _resolve_config_path(
        brand_config.app.database, scan_working_directory
    )
    brand_config.whitelist.file = _resolve_config_path(
        brand_config.whitelist.file, scan_working_directory
    )
    session_factory = get_session_factory(brand_config.app.database)
    executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="brandguard-scan")
    jobs: dict[str, ScanJob] = {}
    jobs_lock = threading.Lock()

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        yield
        executor.shutdown(wait=False, cancel_futures=True)

    app = FastAPI(title="BrandGuard", docs_url=None, redoc_url=None, lifespan=lifespan)
    app.state.brand_config = brand_config
    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

    @app.get("/", include_in_schema=False)
    def index() -> FileResponse:
        return FileResponse(STATIC_DIR / "index.html")

    @app.get("/details", include_in_schema=False)
    def candidate_details_page() -> FileResponse:
        return FileResponse(STATIC_DIR / "details.html")

    @app.get("/api/config")
    def read_config() -> dict:
        crawler = brand_config.crawler
        return {
            "crawler_mode": crawler.mode,
            "self_hosted_url": crawler.base_url,
            "cloud_key_configured": bool(
                os.getenv(crawler.api_key_env)
                or os.getenv("FC_API_KEY")
                or os.getenv("FIRECRAWL_API_KEY")
            ),
        }

    @app.get("/api/scans")
    def list_scans() -> list[dict]:
        with session_factory() as session:
            scans = session.execute(
                select(Scan).order_by(Scan.id.desc()).limit(50)
            ).scalars().all()
            return [
                {
                    "id": scan.id,
                    "domain": scan.brand_domain,
                    "status": scan.status,
                    "created_at": scan.created_at.isoformat() if scan.created_at else None,
                }
                for scan in scans
            ]

    @app.get("/api/scans/{scan_id}")
    def scan_report(scan_id: int) -> dict:
        with session_factory() as session:
            try:
                return ReportBuilder(session).build(scan_id)
            except ValueError as exc:
                raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.get("/api/scans/{scan_id}/candidate")
    def candidate_report(scan_id: int, domain: str) -> dict:
        try:
            normalized_domain = normalize_domain(domain)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        with session_factory() as session:
            try:
                report = ReportBuilder(session).build(scan_id)
            except ValueError as exc:
                raise HTTPException(status_code=404, detail=str(exc)) from exc
        candidate = next(
            (
                item
                for item in report["candidates"]
                if item["domain"] == normalized_domain
            ),
            None,
        )
        if candidate is None:
            raise HTTPException(status_code=404, detail="Candidate not found")
        return {
            "scan": {
                "id": report["scan"]["id"],
                "brand_domain": report["scan"]["brand_domain"],
                "status": report["scan"]["status"],
            },
            "candidate": candidate,
        }

    @app.get("/api/scans/{scan_id}/narrative", response_class=Response)
    def scan_narrative(scan_id: int, domain: str | None = None) -> Response:
        with session_factory() as session:
            try:
                report = ReportBuilder(session).build(scan_id)
            except ValueError as exc:
                raise HTTPException(status_code=404, detail=str(exc)) from exc
        if domain is None:
            narrative = build_narrative_report(report)
            filename = f"brandguard_scan_{scan_id}.txt"
        else:
            try:
                normalized_domain = normalize_domain(domain)
            except ValueError as exc:
                raise HTTPException(status_code=422, detail=str(exc)) from exc
            candidate = next(
                (
                    item
                    for item in report["candidates"]
                    if item["domain"] == normalized_domain
                ),
                None,
            )
            if candidate is None:
                raise HTTPException(status_code=404, detail="Candidate not found")
            narrative = build_candidate_narrative(
                candidate,
                report["scan"]["brand_domain"],
                scan_id,
            )
            filename = f"brandguard_scan_{scan_id}_candidate.txt"
        return Response(
            narrative,
            media_type="text/plain; charset=utf-8",
            headers={
                "Content-Disposition": f'attachment; filename="{filename}"'
            },
        )

    @app.get("/api/scans/{scan_id}/downloads/{report_format}")
    def download_report(
        scan_id: int,
        report_format: Literal["csv", "json", "html"],
    ) -> FileResponse:
        with session_factory() as session:
            try:
                report = ReportBuilder(session).build(scan_id)
            except ValueError as exc:
                raise HTTPException(status_code=404, detail=str(exc)) from exc

        writers = {
            "csv": write_csv_report,
            "json": write_json_report,
            "html": write_html_report,
        }
        path = writers[report_format](report, brand_config.app.output_dir, scan_id)
        return FileResponse(
            path,
            filename=path.name,
            media_type={
                "csv": "text/csv",
                "json": "application/json",
                "html": "text/html",
            }[report_format],
        )

    @app.get("/api/scans/{scan_id}/assets/{kind}")
    def scan_asset(
        scan_id: int,
        kind: Literal[
            "screenshot",
            "firecrawl-screenshot",
            "logo",
            "html",
            "cleaned-html",
            "markdown",
        ],
        domain: str,
    ) -> Response:
        with session_factory() as session:
            scan = session.get(Scan, scan_id)
            if scan is None:
                raise HTTPException(status_code=404, detail="Scan not found")
            try:
                normalized_domain = normalize_domain(domain)
            except ValueError as exc:
                raise HTTPException(status_code=422, detail=str(exc)) from exc
            if normalized_domain != scan.brand_domain:
                candidate = session.execute(
                    select(Domain).where(
                        Domain.scan_id == scan_id,
                        Domain.candidate_domain == normalized_domain,
                    )
                ).scalar_one_or_none()
                if candidate is None:
                    raise HTTPException(status_code=404, detail="Candidate not found")

            path: Path | None
            is_image = kind in ("screenshot", "firecrawl-screenshot", "logo")
            if kind == "logo":
                safe_name = "".join(
                    char if char.isalnum() or char in ".-_@" else "_"
                    for char in normalized_domain
                )
                path = (
                    brand_config.app.data_dir
                    / "snapshots"
                    / str(scan_id)
                    / "logos"
                    / f"{safe_name}.png"
                )
            else:
                crawl = session.execute(
                    select(CrawlResultModel)
                    .where(
                        CrawlResultModel.scan_id == scan_id,
                        CrawlResultModel.domain == normalized_domain,
                    )
                    .order_by(CrawlResultModel.id.desc())
                    .limit(1)
                ).scalar_one_or_none()
                if crawl is None:
                    raise HTTPException(status_code=404, detail="Crawl result not found")
                if kind == "screenshot":
                    path = Path(crawl.screenshot_path) if crawl.screenshot_path else None
                elif kind == "firecrawl-screenshot":
                    metadata = json.loads(crawl.metadata_json)
                    raw_path = metadata.get("brandguard_firecrawl_screenshot_path")
                    path = Path(raw_path) if raw_path else None
                    if path is None:
                        screenshot_url = metadata.get("brandguard_firecrawl_screenshot_url")
                        try:
                            parsed = urlsplit(screenshot_url or "")
                        except ValueError:
                            parsed = None
                        if parsed and parsed.scheme == "https" and parsed.netloc:
                            return RedirectResponse(screenshot_url)
                elif kind == "html":
                    path = Path(crawl.html_path) if crawl.html_path else None
                elif kind == "cleaned-html":
                    metadata = json.loads(crawl.metadata_json)
                    raw_path = metadata.get("brandguard_cleaned_html_path")
                    path = Path(raw_path) if raw_path else None
                else:
                    path = Path(crawl.markdown_path) if crawl.markdown_path else None
            if path is None:
                raise HTTPException(status_code=404, detail="Image not available")
            resolved_path = path.resolve()
            try:
                resolved_path.relative_to(brand_config.app.data_dir.resolve())
            except ValueError as exc:
                raise HTTPException(status_code=404, detail="Image not available") from exc
            if not resolved_path.is_file():
                raise HTTPException(status_code=404, detail="Image not available")
            return FileResponse(
                resolved_path,
                filename=None if is_image else resolved_path.name,
            )

    @app.post("/api/scans/{scan_id}/confirm-phishing")
    def confirm_phishing(
        scan_id: int,
        request: PhishingConfirmationRequest,
    ) -> dict:
        with session_factory() as session:
            scan = session.get(Scan, scan_id)
            if scan is None:
                raise HTTPException(status_code=404, detail="Scan not found")
            candidate = session.execute(
                select(Domain).where(
                    Domain.scan_id == scan_id,
                    Domain.candidate_domain == request.domain,
                )
            ).scalar_one_or_none()
            if candidate is None:
                raise HTTPException(status_code=404, detail="Candidate not found")

            dataset_name = f"web-confirmation-scan-{scan_id}"
            label = session.execute(
                select(DatasetLabel).where(
                    DatasetLabel.dataset_name == dataset_name,
                    DatasetLabel.domain == request.domain,
                    DatasetLabel.origin_domain == scan.brand_domain,
                )
            ).scalar_one_or_none()
            if label is None:
                label = DatasetLabel(
                    dataset_name=dataset_name,
                    domain=request.domain,
                    origin_domain=scan.brand_domain,
                    label="malicious",
                    metadata_json=json.dumps({
                        "source": "web_ui_manual_confirmation",
                        "scan_id": scan_id,
                        "confirmed_at": datetime.now(timezone.utc).isoformat(),
                    }),
                )
                session.add(label)
                session.commit()
            return {
                "scan_id": scan_id,
                "domain": request.domain,
                "label": label.label,
            }

    @app.post("/api/scans", status_code=202)
    def start_scan(request: ScanRequest) -> dict:
        command = [
            sys.executable,
            "-m",
            "brandguard.main",
            "scan",
            request.domain,
            "--max-candidates",
            str(request.max_candidates),
            "--firecrawl-mode",
            request.firecrawl_mode,
            "--format",
            "json,csv,html",
        ]
        if resolved_config_path:
            command.extend(["--config", str(resolved_config_path)])
        if request.refresh:
            command.append("--refresh")

        environment = os.environ.copy()
        environment["PYTHONUTF8"] = "1"
        environment["BRANDGUARD_WEB_PROGRESS"] = "1"
        with jobs_lock:
            if any(
                job.future is not None and not job.future.done()
                for job in jobs.values()
            ):
                raise HTTPException(status_code=409, detail="A scan is already running")
            job = ScanJob(request.domain)
            future = executor.submit(
                _run_scan_process,
                command,
                scan_working_directory,
                environment,
                job.update_progress,
            )
            job.future = future
            jobs[job.id] = job
            for old_id, old_job in list(jobs.items()):
                if (
                    old_job.future is not None
                    and old_job.future.done()
                    and old_id != job.id
                ):
                    del jobs[old_id]
            return job.to_dict()

    @app.get("/api/jobs/{job_id}")
    def scan_job(job_id: str) -> dict:
        with jobs_lock:
            job = jobs.get(job_id)
        if job is None:
            raise HTTPException(status_code=404, detail="Scan job not found")
        return job.to_dict(include_output=True)

    return app
