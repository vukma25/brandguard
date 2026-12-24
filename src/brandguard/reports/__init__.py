import json
from pathlib import Path


def write_json_report(report: dict, output_dir: Path, scan_id: int) -> Path:
    output_dir.mkdir(parents=True, exist_ok=True)
    path = output_dir / f"brandguard_scan_{scan_id}.json"
    path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    return path
