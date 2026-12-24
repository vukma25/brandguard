from html import escape
import json
from pathlib import Path
from urllib.parse import urlsplit

from brandguard.reports.narrative_report import build_narrative_report


def _value(value) -> str:
    if value is None:
        return "missing"
    if isinstance(value, float):
        return f"{value:.3f}"
    return escape(str(value))


def _file_uri(path: Path) -> str:
    return escape(path.resolve().as_uri())


def write_html_report(report: dict, output_dir: Path, scan_id: int) -> Path:
    output_dir.mkdir(parents=True, exist_ok=True)
    path = output_dir / f"brandguard_scan_{scan_id}.html"
    scan = report["scan"]
    summary = report["summary"]
    level_counts = summary["risk_levels"]

    rows = []
    for candidate in report["candidates"]:
        screenshot = candidate["crawl"]["screenshot_path"]
        skip_reason = candidate["crawl"].get("skip_reason")
        html_snapshots = []
        for label, snapshot_key in (
            ("Raw HTML", "html_path"),
            ("Cleaned HTML", "cleaned_html_path"),
        ):
            snapshot_value = candidate["crawl"].get(snapshot_key)
            if snapshot_value:
                snapshot_path = Path(snapshot_value)
                if snapshot_path.exists():
                    html_snapshots.append(
                        f'<a href="{_file_uri(snapshot_path)}">{label}</a>'
                    )
        html_snapshots_html = "<br>".join(html_snapshots) or "Not captured"
        screenshot_html = "No screenshot"
        if screenshot:
            screenshot_path = Path(screenshot)
            if screenshot_path.exists():
                screenshot_html = (
                    f'<img src="{_file_uri(screenshot_path)}" '
                    'alt="Candidate screenshot">'
                )

        firecrawl_screenshot_html = "Not captured"
        firecrawl_screenshot_path = candidate["crawl"].get("firecrawl_screenshot_path")
        firecrawl_screenshot_url = candidate["crawl"].get("firecrawl_screenshot_url")
        if firecrawl_screenshot_path:
            saved_path = Path(firecrawl_screenshot_path)
            if saved_path.exists():
                firecrawl_screenshot_html = (
                    f'<img src="{_file_uri(saved_path)}" '
                    'alt="Firecrawl screenshot">'
                )
        elif firecrawl_screenshot_url:
            try:
                parsed_screenshot_url = urlsplit(firecrawl_screenshot_url)
            except ValueError:
                parsed_screenshot_url = None
            if (
                parsed_screenshot_url
                and parsed_screenshot_url.scheme in ("http", "https")
                and parsed_screenshot_url.netloc
            ):
                firecrawl_screenshot_html = (
                    f'<a href="{escape(firecrawl_screenshot_url)}" '
                    'target="_blank" rel="noopener noreferrer">'
                    "Open temporary Firecrawl screenshot</a>"
                )
        if candidate["crawl"].get("firecrawl_screenshot_error"):
            firecrawl_screenshot_html = escape(
                candidate["crawl"]["firecrawl_screenshot_error"]
            )

        rows.append(
            "<tr>"
            f"<td>{escape(candidate['domain'])}</td>"
            f"<td>{escape(str(candidate['fuzzer'] or '-'))}</td>"
            f"<td>{escape(candidate['dns_status'])}</td>"
            f"<td>{escape(candidate['http_status'])}</td>"
            f"<td>{escape(str(candidate['redirect_url'] or '-'))}</td>"
            f"<td>{escape(candidate['crawl']['status'])}"
            f"{'<br>' + escape(skip_reason) if skip_reason else ''}</td>"
            f"<td>{html_snapshots_html}</td>"
            f"<td>{firecrawl_screenshot_html}</td>"
            f"<td>{_value(candidate['risk_score'])}</td>"
            f"<td>{_value(candidate['feature_coverage'])}</td>"
            f"<td>{escape(candidate['risk_level'])}</td>"
            f"<td>{escape(', '.join(candidate['missing_features']) or 'none')}</td>"
            f"<td>{screenshot_html}</td>"
            "</tr>"
        )

    error_rows = []
    for error in report["errors"]:
        if error["network_error"] or error["crawl_error"]:
            error_rows.append(
                "<li><strong>"
                + escape(error["domain"])
                + "</strong>: "
                + escape(str(error["network_error"] or error["crawl_error"]))
                + "</li>"
            )

    html = f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>BrandGuard scan {scan_id}</title>
  <style>
    body {{ font-family: system-ui, sans-serif; margin: 2rem; color: #172033; }}
    .summary {{ display: grid; grid-template-columns: repeat(4, minmax(120px, 1fr)); gap: 1rem; }}
    .card {{ border: 1px solid #dce2ea; border-radius: 8px; padding: 1rem; }}
    table {{ border-collapse: collapse; width: 100%; margin-top: 1.5rem; }}
    th, td {{ border: 1px solid #dce2ea; padding: .5rem; text-align: left; vertical-align: top; }}
    th {{ background: #f5f7fa; }}
    img {{ max-width: 240px; max-height: 160px; }}
  </style>
</head>
<body>
  <h1>BrandGuard scan report</h1>
  <p><strong>Brand domain:</strong> {escape(scan['brand_domain'])}</p>
  <p><strong>Scan ID:</strong> {scan['id']} &nbsp; <strong>Status:</strong> {escape(scan['status'])}</p>
  <section class="summary">
    <div class="card"><strong>Candidate count</strong><br>{summary['candidate_count']}</div>
    <div class="card"><strong>Crawled</strong><br>{summary['crawled_count']}</div>
    <div class="card"><strong>LOW</strong><br>{level_counts['LOW']} &nbsp; <strong>MEDIUM</strong> {level_counts['MEDIUM']}</div>
    <div class="card"><strong>HIGH</strong> {level_counts['HIGH']} &nbsp; <strong>CRITICAL</strong> {level_counts['CRITICAL']}</div>
  </section>
  <h2>Candidate summary</h2>
  <table>
    <thead><tr><th>Domain</th><th>Fuzzer</th><th>DNS</th><th>HTTP</th><th>Redirect target</th><th>Crawl</th><th>HTML snapshots</th><th>Firecrawl screenshot</th><th>Risk</th><th>Coverage</th><th>Level</th><th>Missing</th><th>Visual comparison</th></tr></thead>
    <tbody>{''.join(rows)}</tbody>
  </table>
  <h2>Errors and limitations</h2>
  <ul>{''.join(error_rows) or '<li>No reported processing errors.</li>'}</ul>
  <ul>{''.join('<li>' + escape(item) + '</li>' for item in report['limitations'])}</ul>
  <h2>Investigation narrative</h2>
  <pre>{escape(build_narrative_report(report))}</pre>
  <h2>Complete report data</h2>
  <details><summary>Show complete JSON data</summary><pre>{escape(json.dumps(report, ensure_ascii=False, indent=2))}</pre></details>
</body>
</html>
"""
    path.write_text(html, encoding="utf-8")
    return path
