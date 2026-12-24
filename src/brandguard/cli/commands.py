import json
import time
from datetime import datetime, timezone
from pathlib import Path

import typer
from rich.console import Console
from rich.table import Table

from brandguard.core.config import load_config
from brandguard.core.progress import emit_progress
from brandguard.core.schemas import CrawlResult, DnstwistDomain, DNSResult, HTTPResult
from brandguard.discovery.dnstwist_adapter import DnstwistAdapter
from brandguard.discovery.deduplicator import deduplicate, limit_candidates
from brandguard.discovery.domain_normalizer import normalize_domain
from brandguard.discovery.whitelist import Whitelist
from brandguard.network.availability_checker import (
    AvailabilityChecker,
    redirect_targets_domain,
)
from brandguard.network.filter import run_dns_precheck
from brandguard.crawler.crawl_manager import CrawlManager
from brandguard.crawler.firecrawl_client import FirecrawlClient
from brandguard.analysis.similarity_analyzer import SimilarityAnalyzer
from brandguard.scoring.risk_scorer import RiskScorer
from brandguard.reports.report_builder import ReportBuilder
from brandguard.reports.json_report import write_json_report
from brandguard.reports.csv_report import write_csv_report
from brandguard.reports.html_report import write_html_report
from brandguard.evaluation.dataset_loader import DatasetLoader
from brandguard.evaluation.evaluator import Evaluator
from brandguard.evaluation.website_corpus import WebsiteCorpusEvaluator
from brandguard.storage.models import DatasetLabel, ProcessingError
from brandguard.storage.database import get_session_factory
from brandguard.storage.scan_cleanup import delete_scan_data
from brandguard.storage.models import (
    Domain,
    NetworkCache,
    NetworkCheck,
    Scan,
    SimilarityResult as SimilarityResultModel,
    RiskAssessment as RiskAssessmentModel,
)
from brandguard.core.optimization import (
    cleanup_cache,
    prune_snapshot_directories,
)
from sqlalchemy import select

app = typer.Typer(
    name="brandguard",
    help="Discover and assess brand impersonation domains.",
    no_args_is_help=True,
)
console = Console()
TOTAL_SCAN_PHASES = 8


def _emit_crawl_progress(
    event: dict[str, object],
    phase: int = 5,
    stage: str | None = None,
) -> None:
    event_details = {
        key: value for key, value in event.items() if key not in {"stage", "message"}
    }
    emit_progress(
        stage or str(event.get("stage", "crawl")),
        str(event.get("message", "")),
        phase=phase,
        total_phases=TOTAL_SCAN_PHASES,
        **event_details,
    )


def _has_origin_information(result: CrawlResult) -> bool:
    if result.status != "completed":
        return False

    if any(
        isinstance(value, str) and value.strip()
        for value in (result.html, result.cleaned_html, result.markdown)
    ):
        return True
    if any(str(value).strip() for value in (*result.links, *result.images)):
        return True

    metadata = result.metadata
    if any(
        isinstance(metadata.get(key), str) and metadata[key].strip()
        for key in ("title", "description", "ogTitle", "ogDescription")
    ):
        return True
    if result.screenshot_path and Path(result.screenshot_path).is_file():
        return True
    if metadata.get("brandguard_firecrawl_screenshot_url"):
        return True
    screenshot_path = metadata.get("brandguard_firecrawl_screenshot_path")
    return bool(screenshot_path and Path(screenshot_path).is_file())


@app.command()
def scan(
    domain: str = typer.Argument(..., help="Brand domain, for example example.com"),
    config: Path | None = typer.Option(None, "--config", help="YAML configuration file"),
    output: Path | None = typer.Option(None, "--output", help="Report output directory"),
    refresh: bool = typer.Option(False, "--refresh", help="Bypass cached data"),
    resume: bool = typer.Option(False, "--resume", help="Resume an interrupted scan"),
    max_candidates: int | None = typer.Option(
        None,
        "--max-candidates",
        help="Limit newly discovered candidates to process; ignored when resuming",
    ),
    crawler: str = typer.Option("firecrawl", "--crawler", help="Crawler provider"),
    firecrawl_mode: str | None = typer.Option(
        None,
        "--firecrawl-mode",
        help="Cloud or self-hosted",
    ),
    format: str = typer.Option(
        "json,csv,html",
        "--format",
        help="Comma-separated report formats: json,csv,html",
    ),
    batch_size: int | None = typer.Option(
        None,
        "--batch-size",
        help="Candidate batch size for memory-bounded processing",
    ),
    profile: bool = typer.Option(
        False,
        "--profile",
        help="Display elapsed Phase 8 profiling information",
    ),
) -> None:
    try:
        started_at = time.perf_counter()
        emit_progress(
            "preparing",
            "Đang kiểm tra domain và tải cấu hình",
            phase=1,
            total_phases=TOTAL_SCAN_PHASES,
        )
        brand_domain = normalize_domain(domain)
        brand_config = load_config(config)
        if output:
            brand_config.app.output_dir = output

        brand_config.app.data_dir.mkdir(parents=True, exist_ok=True)
        brand_config.app.output_dir.mkdir(parents=True, exist_ok=True)
        if crawler.lower() != "firecrawl":
            raise ValueError("Only the firecrawl crawler is supported in this phase")
        if firecrawl_mode:
            normalized_mode = firecrawl_mode.lower()
            if normalized_mode not in ("cloud", "self-hosted"):
                raise ValueError("--firecrawl-mode must be cloud or self-hosted")
            brand_config.crawler.mode = normalized_mode
        effective_batch_size = batch_size or brand_config.optimization.batch_size
        if effective_batch_size < 1:
            raise ValueError("--batch-size must be at least 1")
        if max_candidates is not None and max_candidates < 1:
            raise ValueError("--max-candidates must be at least 1")

        Session = get_session_factory(brand_config.app.database)
        with Session() as session:
            cleanup_cache(
                session,
                brand_config.optimization.cache_cleanup_ttl_seconds,
            )
            prune_snapshot_directories(
                brand_config.app.data_dir / "snapshots",
                brand_config.optimization.snapshot_retention_days,
            )
            scan_row = None
            candidates: list[DnstwistDomain] = []
            if resume:
                scan_row = session.execute(
                    select(Scan)
                    .where(Scan.brand_domain == brand_domain, Scan.status == "running")
                    .order_by(Scan.id.desc())
                    .limit(1)
                ).scalar_one_or_none()
            if scan_row is None:
                scan_row = Scan(brand_domain=brand_domain, status="running")
                session.add(scan_row)
                session.flush()
            else:
                existing_domains = session.execute(
                    select(Domain).where(Domain.scan_id == scan_row.id)
                ).scalars().all()
                candidates = [
                    DnstwistDomain.model_validate_json(
                        json.dumps({"domain": row.candidate_domain, "fuzzer": row.fuzzer, **json.loads(row.raw_json)})
                    )
                    for row in existing_domains
                ]

            try:
                whitelist = (
                    Whitelist.from_yaml(brand_config.whitelist.file)
                    if not candidates
                    else None
                )
                firecrawl = FirecrawlClient(
                    mode=brand_config.crawler.mode,
                    base_url=brand_config.crawler.base_url,
                    api_key_env=brand_config.crawler.api_key_env,
                    api_endpoint_env=brand_config.crawler.api_endpoint_env,
                    timeout=brand_config.crawler.timeout,
                    retries=brand_config.crawler.retries,
                    max_redirects=brand_config.crawler.max_redirects,
                    max_response_size_mb=brand_config.crawler.max_response_size_mb,
                    allow_private_network=(
                        brand_config.crawler.allow_private_network
                        or brand_config.crawler.local_testing_mode
                        or brand_config.network.local_testing_mode
                    ),
                    formats=brand_config.crawler.formats,
                    progress_callback=lambda event: _emit_crawl_progress(
                        event,
                        phase=2,
                        stage="reference",
                    ),
                )
                reference_root = Path.cwd() / "references" / brand_domain
                emit_progress(
                    "reference",
                    f"Đang thu thập dữ liệu trang gốc {brand_domain} trước khi tạo biến thể",
                    phase=2,
                    total_phases=TOTAL_SCAN_PHASES,
                    domain=brand_domain,
                )
                origin_crawl_manager = CrawlManager(
                    client=firecrawl,
                    session=session,
                    scan_id=scan_row.id,
                    snapshot_dir=brand_config.app.data_dir / "snapshots" / str(scan_row.id),
                    concurrency=1,
                    cache_ttl_seconds=brand_config.crawler.cache_ttl_seconds,
                    refresh=True,
                    progress_callback=lambda event: _emit_crawl_progress(
                        event,
                        phase=2,
                        stage="reference",
                    ),
                    reference_domain=brand_domain,
                    reference_dir=reference_root,
                )
                origin_results = origin_crawl_manager.crawl_many([
                    (brand_domain, f"https://{brand_domain}"),
                ])
                origin_result = origin_results.get(brand_domain)
                if origin_result is None or not _has_origin_information(origin_result):
                    error_detail = (
                        origin_result.error
                        if origin_result and origin_result.error
                        else "không trích xuất được nội dung, metadata, liên kết, ảnh hoặc screenshot"
                    )
                    raise RuntimeError(
                        f"Không lấy được thông tin hữu ích từ trang gốc {brand_domain} "
                        f"({error_detail}); dừng trước khi tạo biến thể."
                    )
                emit_progress(
                    "reference",
                    f"Đã lưu thông tin trang gốc tại {reference_root}",
                    phase=2,
                    total_phases=TOTAL_SCAN_PHASES,
                    domain=brand_domain,
                    state="completed",
                )

                if not candidates:
                    emit_progress(
                        "discovery",
                        "Đang tạo danh sách biến thể bằng dnstwist",
                        phase=3,
                        total_phases=TOTAL_SCAN_PHASES,
                    )
                    candidates = DnstwistAdapter().discover(
                        brand_domain,
                        check_dns=brand_config.dnstwist.check_dns,
                        use_lsh=brand_config.dnstwist.use_lsh,
                        use_phash=brand_config.dnstwist.use_phash,
                    )
                    candidates = deduplicate(candidates, brand_domain)
                    if whitelist is not None:
                        candidates = [
                            candidate
                            for candidate in candidates
                            if not whitelist.contains(candidate.domain)
                        ]
                    candidates = limit_candidates(candidates, max_candidates)

                    for candidate in candidates:
                        session.add(
                            Domain(
                                scan_id=scan_row.id,
                                candidate_domain=candidate.domain,
                                fuzzer=candidate.fuzzer,
                                raw_json=json.dumps(candidate.raw, ensure_ascii=False),
                            )
                        )
                    session.commit()

                emit_progress(
                    "discovery",
                    f"Đã chuẩn bị {len(candidates)} candidate",
                    phase=3,
                    total_phases=TOTAL_SCAN_PHASES,
                    candidate_count=len(candidates),
                )
                now = datetime.now(timezone.utc)
                dns_results: dict[str, DNSResult] = {}
                availability: dict[str, HTTPResult] = {}
                uncached_domains: list[str] = []
                network_display: dict[str, tuple[str, str, str]] = {}

                for candidate in candidates:
                    domain = candidate.domain
                    cached = None
                    if not refresh:
                        cached = session.execute(
                            select(NetworkCache).where(NetworkCache.domain == domain)
                        ).scalar_one_or_none()
                    if cached is not None:
                        cached_checked_at = cached.checked_at
                        if cached_checked_at.tzinfo is None:
                            cached_checked_at = cached_checked_at.replace(tzinfo=timezone.utc)
                        age = (now - cached_checked_at).total_seconds()
                        if age <= brand_config.network.cache_ttl_seconds:
                            dns_records = json.loads(cached.dns_records_json)
                            dns_results[domain] = DNSResult(
                                domain=domain,
                                status=cached.dns_status,
                                a=dns_records.get("A", []),
                                aaaa=dns_records.get("AAAA", []),
                                cname=dns_records.get("CNAME", []),
                                ns=dns_records.get("NS", []),
                                mx=dns_records.get("MX", []),
                                error=cached.error if cached.dns_status == "error" else None,
                            )
                            if cached.http_status != "unknown":
                                availability[domain] = HTTPResult(
                                    domain=domain,
                                    status=cached.http_status,
                                    url=cached.http_url,
                                    status_code=cached.http_code,
                                    redirect_url=cached.redirect_url,
                                    error=cached.error,
                                )
                            continue
                    uncached_domains.append(domain)

                emit_progress(
                    "network",
                    f"Đang kiểm tra DNS cho {len(uncached_domains)} domain",
                    phase=4,
                    total_phases=TOTAL_SCAN_PHASES,
                    candidate_count=len(uncached_domains),
                )
                live_dns = run_dns_precheck(
                    uncached_domains,
                    timeout=brand_config.network.dns_timeout,
                    concurrency=brand_config.network.concurrency,
                )
                dns_results.update(live_dns)

                resolved_domains = [
                    domain
                    for domain, result in live_dns.items()
                    if result.status == "resolved"
                ]
                emit_progress(
                    "network",
                    f"Đang kiểm tra HTTP/HTTPS cho {len(resolved_domains)} domain",
                    phase=4,
                    total_phases=TOTAL_SCAN_PHASES,
                    candidate_count=len(resolved_domains),
                )
                availability.update(
                    AvailabilityChecker(
                        timeout=brand_config.network.timeout,
                        concurrency=brand_config.network.concurrency,
                        retries=brand_config.network.retries,
                        max_redirects=brand_config.network.max_redirects,
                        allow_private_network=(
                            brand_config.network.allow_private_network
                            or brand_config.network.local_testing_mode
                        ),
                    ).check_many(resolved_domains)
                )

                for candidate in candidates:
                    domain = candidate.domain
                    dns = dns_results.get(domain, DNSResult(domain=domain, status="error"))
                    http = availability.get(domain)

                    if http is None:
                        if dns.status == "resolved":
                            http_status = "unavailable"
                            http_url = None
                            http_code = None
                            redirect_url = None
                            http_error = "HTTP/HTTPS check not performed"
                        else:
                            http_status = "skipped"
                            http_url = None
                            http_code = None
                            redirect_url = None
                            http_error = None
                    else:
                        http_status = http.status
                        http_url = http.url
                        http_code = http.status_code
                        redirect_url = http.redirect_url
                        http_error = http.error

                    dns_records = {
                        "A": dns.a,
                        "AAAA": dns.aaaa,
                        "CNAME": dns.cname,
                        "NS": dns.ns,
                        "MX": dns.mx,
                    }
                    session.add(
                        NetworkCheck(
                            scan_id=scan_row.id,
                            candidate_domain=domain,
                            dns_status=dns.status,
                            dns_records_json=json.dumps(dns_records, ensure_ascii=False),
                            http_status=http_status,
                            http_url=http_url,
                            http_code=http_code,
                            redirect_url=redirect_url,
                            error=dns.error or http_error,
                            checked_at=now,
                        )
                    )
                    network_display[domain] = (
                        dns.status,
                        http_status,
                        http_url or "",
                    )

                    if refresh:
                        cached = session.execute(
                            select(NetworkCache).where(NetworkCache.domain == domain)
                        ).scalar_one_or_none()
                    else:
                        cached = session.execute(
                            select(NetworkCache).where(NetworkCache.domain == domain)
                        ).scalar_one_or_none()
                    if cached is None:
                        cached = NetworkCache(domain=domain)
                        session.add(cached)
                    cached.dns_status = dns.status
                    cached.dns_records_json = json.dumps(dns_records, ensure_ascii=False)
                    cached.http_status = http_status
                    cached.http_url = http_url
                    cached.http_code = http_code
                    cached.redirect_url = redirect_url
                    cached.error = dns.error or http_error
                    cached.checked_at = now

                emit_progress(
                    "network",
                    "Đã hoàn tất kiểm tra DNS và HTTP/HTTPS",
                    phase=4,
                    total_phases=TOTAL_SCAN_PHASES,
                    candidate_count=len(candidates),
                )
                targets: list[tuple[str, str]] = []
                redirected_to_origin: dict[str, str] = {}
                for candidate in candidates:
                    http = availability.get(candidate.domain)
                    if http is not None and http.status == "available" and http.url:
                        if (
                            http.redirect_url
                            and redirect_targets_domain(http.redirect_url, brand_domain)
                        ):
                            redirected_to_origin[candidate.domain] = http.redirect_url
                            continue
                        targets.append((candidate.domain, http.url))

                emit_progress(
                    "crawl",
                    f"Bắt đầu thu thập nội dung cho {len(targets)} trang",
                    phase=5,
                    total_phases=TOTAL_SCAN_PHASES,
                    completed=0,
                    total=len(targets),
                )
                crawl_manager = CrawlManager(
                    client=firecrawl,
                    session=session,
                    scan_id=scan_row.id,
                    snapshot_dir=brand_config.app.data_dir / "snapshots" / str(scan_row.id),
                    concurrency=brand_config.crawler.concurrency,
                    cache_ttl_seconds=brand_config.crawler.cache_ttl_seconds,
                    refresh=refresh,
                    progress_callback=_emit_crawl_progress,
                )
                crawl_results = crawl_manager.crawl_many(targets)
                completed_crawls = 1 + sum(
                    1 for result in crawl_results.values() if result.status == "completed"
                )

                emit_progress(
                    "analysis",
                    "Đang so sánh HTML, text, screenshot và logo",
                    phase=6,
                    total_phases=TOTAL_SCAN_PHASES,
                    candidate_count=len(candidates),
                )
                similarity_results = SimilarityAnalyzer(
                    session=session,
                    scan_id=scan_row.id,
                    snapshot_dir=brand_config.app.data_dir / "snapshots" / str(scan_row.id),
                    html_config=brand_config.similarity.html,
                    text_config=brand_config.similarity.text,
                    visual_config=brand_config.similarity.visual,
                    logo_config=brand_config.similarity.logo,
                    batch_size=effective_batch_size,
                ).analyze(
                    brand_domain,
                    [candidate.domain for candidate in candidates],
                    redirected_to_origin=redirected_to_origin,
                )
                emit_progress(
                    "scoring",
                    "Đang tính risk score cho candidate",
                    phase=7,
                    total_phases=TOTAL_SCAN_PHASES,
                    candidate_count=len(candidates),
                )
                risk_results = RiskScorer(
                    weights=brand_config.risk_scoring.weights,
                    thresholds=brand_config.risk_scoring.thresholds,
                    session=session,
                    scan_id=scan_row.id,
                ).score_many(similarity_results.values())

                scan_row.status = "completed"
                session.commit()

                formats = {
                    item.strip().lower()
                    for item in format.split(",")
                    if item.strip()
                }
                invalid_formats = formats - {"json", "csv", "html"}
                if invalid_formats:
                    raise ValueError(
                        "Unsupported report format(s): " + ", ".join(sorted(invalid_formats))
                    )
                emit_progress(
                    "report",
                    "Đang tạo báo cáo JSON/CSV/HTML",
                    phase=8,
                    total_phases=TOTAL_SCAN_PHASES,
                    formats=sorted(formats),
                )
                report = ReportBuilder(session).build(scan_row.id)
                report_paths: list[Path] = []
                if "json" in formats:
                    report_paths.append(
                        write_json_report(report, brand_config.app.output_dir, scan_row.id)
                    )
                if "csv" in formats:
                    report_paths.append(
                        write_csv_report(report, brand_config.app.output_dir, scan_row.id)
                    )
                if "html" in formats:
                    report_paths.append(
                        write_html_report(report, brand_config.app.output_dir, scan_row.id)
                    )
                emit_progress(
                    "completed",
                    f"Quét hoàn tất với {len(candidates)} candidate",
                    phase=TOTAL_SCAN_PHASES,
                    total_phases=TOTAL_SCAN_PHASES,
                    state="completed",
                )
            except Exception as exc:
                session.rollback()
                failed_scan = session.get(Scan, scan_row.id)
                if failed_scan is not None:
                    failed_scan.status = "failed"
                    session.add(ProcessingError(
                        scan_id=scan_row.id,
                        stage="scan",
                        error_type=type(exc).__name__,
                        message=str(exc),
                    ))
                    session.commit()
                raise

        table = Table(title=f"BrandGuard discovery: {brand_domain}")
        table.add_column("Candidate")
        table.add_column("Fuzzer")
        table.add_column("A")
        table.add_column("AAAA")
        table.add_column("IP")
        table.add_column("MX")
        table.add_column("CNAME")
        table.add_column("DNS")
        table.add_column("HTTP")
        table.add_column("URL")
        table.add_column("HTML")
        table.add_column("Text")
        table.add_column("Visual")
        table.add_column("Logo")
        table.add_column("Missing")
        table.add_column("Risk")
        table.add_column("Coverage")
        table.add_column("Level")

        for candidate in candidates:
            dns_status, http_status, http_url = network_display.get(
                candidate.domain, ("unknown", "unknown", "")
            )
            dns = dns_results.get(candidate.domain, DNSResult(
                domain=candidate.domain,
                status="unknown",
                a=candidate.dns_a,
                aaaa=candidate.dns_aaaa,
                cname=candidate.dns_cname,
                mx=candidate.dns_mx,
            ))
            addresses = list(dict.fromkeys([*dns.a, *dns.aaaa]))
            similarity = similarity_results.get(candidate.domain)
            def score(value):
                return "missing" if value is None else f"{value:.3f}"
            missing = ",".join(similarity.missing_features) if similarity else "missing"
            risk = risk_results.get(candidate.domain)
            risk_score = "unknown" if risk is None or risk.risk_score is None else f"{risk.risk_score:.3f}"
            coverage = f"{risk.feature_coverage:.3f}" if risk else "0.000"
            risk_level = risk.risk_level if risk else "UNKNOWN"
            table.add_row(
                candidate.domain,
                candidate.fuzzer or "",
                ", ".join(dns.a or candidate.dns_a),
                ", ".join(dns.aaaa or candidate.dns_aaaa),
                ", ".join(addresses),
                ", ".join(dns.mx or candidate.dns_mx),
                ", ".join(dns.cname or candidate.dns_cname),
                dns_status,
                http_status,
                http_url,
                score(similarity.html_similarity if similarity else None),
                score(similarity.text_similarity if similarity else None),
                score(similarity.visual_similarity if similarity else None),
                score(similarity.logo_similarity if similarity else None),
                missing,
                risk_score,
                coverage,
                risk_level,
            )
        console.print(table)
        console.print(
            f"[green]Scan {scan_row.id} completed[/green]: "
            f"{len(candidates)} candidates stored in {brand_config.app.database}; "
            f"{completed_crawls} websites crawled"
        )
        for report_path in report_paths:
            console.print(f"[green]Report:[/green] {report_path}")
        if profile or brand_config.optimization.profile:
            elapsed = time.perf_counter() - started_at
            console.print(
                f"[green]Profile:[/green] scan completed in {elapsed:.3f}s "
                f"with batch size {effective_batch_size}"
            )
    except (FileNotFoundError, ValueError, RuntimeError) as exc:
        emit_progress("failed", f"Quét đã dừng: {exc}", state="failed")
        console.print(f"[red]Error:[/red] {exc}")
        raise typer.Exit(code=1)


@app.command("config")
def config_command(
    action: str = typer.Argument(..., help="Use 'validate'"),
    path: Path = typer.Option(Path("config/config.yaml"), "--path", help="YAML configuration file"),
) -> None:
    if action != "validate":
        raise typer.BadParameter("Supported actions: validate")
    try:
        load_config(path)
        console.print(f"[green]Valid configuration:[/green] {path}")
    except (FileNotFoundError, ValueError) as exc:
        console.print(f"[red]Invalid configuration:[/red] {exc}")
        raise typer.Exit(code=1)


@app.command("inspect")
def inspect_scan(
    domain: str = typer.Argument(..., help="Brand domain"),
    config: Path | None = typer.Option(None, "--config", help="YAML configuration file"),
) -> None:
    try:
        brand_domain = normalize_domain(domain)
        brand_config = load_config(config)
        Session = get_session_factory(brand_config.app.database)
        with Session() as session:
            scan_row = session.execute(
                select(Scan)
                .where(Scan.brand_domain == brand_domain)
                .order_by(Scan.id.desc())
                .limit(1)
            ).scalar_one_or_none()
            if scan_row is None:
                console.print(f"[yellow]No scan found for {brand_domain}[/yellow]")
                raise typer.Exit(code=1)

            domain_count = len(session.execute(
                select(Domain).where(Domain.scan_id == scan_row.id)
            ).scalars().all())
            similarities = session.execute(
                select(SimilarityResultModel).where(
                    SimilarityResultModel.scan_id == scan_row.id
                )
            ).scalars().all()
            risks = session.execute(
                select(RiskAssessmentModel).where(
                    RiskAssessmentModel.scan_id == scan_row.id
                )
            ).scalars().all()

            table = Table(title=f"BrandGuard scan {scan_row.id}: {brand_domain}")
            table.add_column("Field")
            table.add_column("Value")
            table.add_row("Status", scan_row.status)
            table.add_row("Candidates", str(domain_count))
            table.add_row("Similarity rows", str(len(similarities)))
            table.add_row("Risk rows", str(len(risks)))
            table.add_row(
                "Database",
                str(brand_config.app.database),
            )
            console.print(table)
    except (FileNotFoundError, ValueError) as exc:
        console.print(f"[red]Error:[/red] {exc}")
        raise typer.Exit(code=1)


@app.command("delete-scan")
def delete_scan_command(
    scan_id: int = typer.Argument(..., help="Exact scan ID to delete"),
    config: Path | None = typer.Option(None, "--config", help="YAML configuration file"),
    yes: bool = typer.Option(False, "--yes", "-y", help="Skip confirmation"),
    force_running: bool = typer.Option(
        False,
        "--force-running",
        help="Allow deleting a scan marked running after its process has stopped",
    ),
) -> None:
    if scan_id < 1:
        raise typer.BadParameter("scan ID must be at least 1")
    try:
        brand_config = load_config(config)
        Session = get_session_factory(brand_config.app.database)
        with Session() as session:
            scan_row = session.get(Scan, scan_id)
            if scan_row is None:
                raise ValueError(f"Scan not found: {scan_id}")
            if scan_row.status == "running" and not force_running:
                raise ValueError(
                    f"Scan {scan_id} is marked running; stop it first or use "
                    "--force-running after confirming no scan process is active"
                )
            if not yes:
                typer.confirm(
                    f"Delete scan {scan_id} ({scan_row.brand_domain}), its related rows, "
                    "snapshots and generated reports?",
                    abort=True,
                )
            result = delete_scan_data(
                session,
                scan_id,
                brand_config.app.data_dir / "snapshots",
                brand_config.app.output_dir,
                allow_running=force_running,
            )

        deleted_rows = sum(result["rows_deleted"].values())
        console.print(
            f"[green]Deleted scan {scan_id}[/green]: {deleted_rows} database rows, "
            f"{result['files_removed']} files/directories"
        )
        for error in result["cleanup_errors"]:
            console.print(f"[red]File cleanup failed:[/red] {error}")
        if result["cleanup_errors"]:
            raise typer.Exit(code=1)
    except (FileNotFoundError, ValueError, RuntimeError) as exc:
        console.print(f"[red]Error:[/red] {exc}")
        raise typer.Exit(code=1)


@app.command("evaluate")
def evaluate(
    dataset: Path = typer.Option(..., "--dataset", help="Dataset directory or manifest"),
    threshold: float = typer.Option(0.5, "--threshold", help="Binary suspicious threshold"),
    config: Path | None = typer.Option(None, "--config", help="YAML configuration file"),
    output: Path | None = typer.Option(None, "--output", help="Evaluation report directory"),
) -> None:
    if threshold < 0 or threshold > 1:
        raise typer.BadParameter("--threshold must be between 0 and 1")
    try:
        brand_config = load_config(config)
        report_dir = output or brand_config.app.output_dir
        report_dir.mkdir(parents=True, exist_ok=True)

        items = DatasetLoader().load(dataset)
        if items and items[0].metadata.get("dataset_format") == "website-samples":
            report = WebsiteCorpusEvaluator(
                brand_config,
                threshold=threshold,
            ).evaluate(items)
        else:
            report = Evaluator(threshold=threshold).evaluate(items)
        report_path = report_dir / "brandguard_evaluation.json"
        report_path.write_text(
            json.dumps(report, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )

        Session = get_session_factory(brand_config.app.database)
        with Session() as session:
            dataset_name = dataset.name if dataset.is_dir() else dataset.stem
            for item in items:
                session.add(DatasetLabel(
                    dataset_name=dataset_name,
                    domain=item.domain,
                    origin_domain=item.origin_domain,
                    label=item.label,
                    source_path=str(dataset.resolve()),
                    metadata_json=json.dumps(item.metadata, ensure_ascii=False),
                ))
            session.commit()

        table = Table(title="BrandGuard evaluation")
        table.add_column("Experiment")
        table.add_column("Count")
        table.add_column("Accuracy")
        table.add_column("Precision")
        table.add_column("Recall")
        table.add_column("F1")
        table.add_column("ROC-AUC")

        metric_rows = {"baseline": report["baseline"], **report["ablation"]}
        if "dnstwist" in report:
            metric_rows["dnstwist_generation"] = report["dnstwist"]["metrics"]
            metric_rows["end_to_end"] = report["end_to_end"]
        for name, metrics in metric_rows.items():
            def metric(value):
                return "n/a" if value is None else f"{value:.3f}"
            table.add_row(
                name,
                str(metrics["count"]),
                metric(metrics["accuracy"]),
                metric(metrics["precision"]),
                metric(metrics["recall"]),
                metric(metrics["f1"]),
                metric(metrics["roc_auc"]),
            )
        console.print(table)
        if report.get("execution_mode") == "offline-local-files-only":
            console.print(
                "[cyan]Offline corpus mode:[/cyan] no DNS, Firecrawl, or public HTTP "
                "requests were made."
            )
        console.print(f"[green]Evaluation report:[/green] {report_path}")
    except (FileNotFoundError, ValueError, RuntimeError) as exc:
        console.print(f"[red]Error:[/red] {exc}")
        raise typer.Exit(code=1)


@app.command("web")
def web_ui(
    config: Path | None = typer.Option(None, "--config", help="YAML configuration file"),
    port: int = typer.Option(8000, "--port", help="Local web UI port"),
) -> None:
    if not 1 <= port <= 65535:
        raise typer.BadParameter("--port must be between 1 and 65535")
    try:
        import uvicorn
    except ImportError as exc:
        console.print(
            "[red]Web dependencies are missing.[/red] "
            'Install them with: python -m pip install -e ".[web]"'
        )
        raise typer.Exit(code=1) from exc

    from brandguard.web.app import create_app

    web_app = create_app(config)
    console.print(f"[green]BrandGuard web UI:[/green] http://127.0.0.1:{port}")
    uvicorn.run(web_app, host="127.0.0.1", port=port, log_level="info")
