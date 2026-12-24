import json
from pathlib import Path

import typer
from rich.console import Console
from rich.table import Table

from brandguard.core.config import load_config
from brandguard.discovery.dnstwist_adapter import DnstwistAdapter
from brandguard.discovery.domain_normalizer import normalize_domain
from brandguard.storage.database import get_session_factory
from brandguard.storage.models import Domain, Scan

app = typer.Typer(
    name="brandguard",
    help="Discover and assess brand impersonation domains.",
    no_args_is_help=True,
)
console = Console()


@app.command()
def scan(
    domain: str = typer.Argument(..., help="Brand domain, for example example.com"),
    config: Path | None = typer.Option(None, "--config", help="YAML configuration file"),
    output: Path | None = typer.Option(None, "--output", help="Report output directory"),
    refresh: bool = typer.Option(False, "--refresh", help="Bypass cached data"),
    resume: bool = typer.Option(False, "--resume", help="Resume an interrupted scan"),
) -> None:
    del refresh, resume
    try:
        brand_domain = normalize_domain(domain)
        brand_config = load_config(config)
        if output:
            brand_config.app.output_dir = output

        brand_config.app.data_dir.mkdir(parents=True, exist_ok=True)
        brand_config.app.output_dir.mkdir(parents=True, exist_ok=True)

        Session = get_session_factory(brand_config.app.database)
        with Session() as session:
            scan_row = Scan(brand_domain=brand_domain, status="running")
            session.add(scan_row)
            session.flush()

            try:
                candidates = DnstwistAdapter().discover(
                    brand_domain,
                    check_dns=brand_config.dnstwist.check_dns,
                )
                for candidate in candidates:
                    session.add(
                        Domain(
                            scan_id=scan_row.id,
                            candidate_domain=candidate.domain,
                            fuzzer=candidate.fuzzer,
                            raw_json=json.dumps(candidate.raw, ensure_ascii=False),
                        )
                    )
                scan_row.status = "completed"
                session.commit()
            except Exception as exc:
                session.rollback()
                scan_row.status = "failed"
                raise

        table = Table(title=f"BrandGuard discovery: {brand_domain}")
        table.add_column("Candidate")
        table.add_column("Fuzzer")
        table.add_column("A")
        table.add_column("CNAME")

        for candidate in candidates:
            table.add_row(
                candidate.domain,
                candidate.fuzzer or "",
                ", ".join(candidate.dns_a),
                ", ".join(candidate.dns_cname),
            )
        console.print(table)
        console.print(
            f"[green]Scan {scan_row.id} completed[/green]: "
            f"{len(candidates)} candidates stored in {brand_config.app.database}"
        )
    except (FileNotFoundError, ValueError, RuntimeError) as exc:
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
