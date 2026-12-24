# DIRECTORY_STRUCTURE

Cau truc thu muc hien tai cua du an BrandGuard.

```text
brandguard/
|-- .env
|-- .github/
|-- .gitignore
|-- .pytest_cache/
|-- ARCHIVE.md
|-- DOCS.md
|-- DIRECTORY_STRUCTURE.md
|-- README.md
|-- docker-compose.yml
|-- pyproject.toml
|
|-- config/
|   |-- config.yaml
|   `-- whitelist.yaml
|
|-- data/
|   |-- .gitkeep
|   |-- brandguard.db
|   `-- snapshots/
|       |-- 1/
|       |   |-- <domain>-<hash>/
|       |   |   |-- page.html
|       |   |   |-- page.md
|       |   |   |-- page.png
|       |   |   `-- page.raw.html
|       |   `-- logos/
|       |       `-- <domain>.png
|       |-- 2/
|       |   `-- <domain>-<hash>/...
|       |-- 3/
|       |   `-- <domain>-<hash>/...
|       `-- 5/
|           `-- <domain>-<hash>/...
|
|-- dataset/
|   |-- domain.txt
|   |-- manifests/
|   |   |-- README.md
|   |   |-- example.yaml
|   |   `-- local.yaml
|   `-- websites/
|       |-- twg.jpg
|       |-- origin/
|       |   `-- index.html
|       `-- candicators/
|           |-- manifest.json
|           |-- twg.jpg
|           `-- thewurldgame.local/
|               `-- index.html
|
|-- references/
|   `-- github.com/
|       `-- scan_5/
|           |-- reference.json
|           |-- page.raw.html
|           |-- page.html
|           |-- page.md
|           `-- page.png
|
|-- reports/
|   |-- .gitkeep
|   |-- brandguard_evaluation.json
|   |-- brandguard_scan_1.json
|   |-- brandguard_scan_10.json
|   |-- brandguard_scan_11.json
|   |-- brandguard_scan_2.csv
|   |-- brandguard_scan_2.json
|   |-- brandguard_scan_3.csv
|   |-- brandguard_scan_3.json
|   |-- brandguard_scan_5.csv
|   |-- brandguard_scan_5.html
|   `-- brandguard_scan_5.json
|
|-- src/
|   |-- brandguard/
|   |   |-- __init__.py
|   |   |-- main.py
|   |   |-- analysis/
|   |   |   |-- __init__.py
|   |   |   |-- html_similarity.py
|   |   |   |-- logo_extractor.py
|   |   |   |-- logo_similarity.py
|   |   |   |-- similarity_analyzer.py
|   |   |   |-- text_similarity.py
|   |   |   `-- visual_similarity.py
|   |   |-- cli/
|   |   |   |-- __init__.py
|   |   |   `-- commands.py
|   |   |-- core/
|   |   |   |-- __init__.py
|   |   |   |-- config.py
|   |   |   |-- optimization.py
|   |   |   |-- progress.py
|   |   |   `-- schemas.py
|   |   |-- crawler/
|   |   |   |-- __init__.py
|   |   |   |-- base.py
|   |   |   |-- crawl_manager.py
|   |   |   `-- firecrawl_client.py
|   |   |-- discovery/
|   |   |   |-- __init__.py
|   |   |   |-- deduplicator.py
|   |   |   |-- dnstwist_adapter.py
|   |   |   |-- domain_normalizer.py
|   |   |   `-- whitelist.py
|   |   |-- evaluation/
|   |   |   |-- __init__.py
|   |   |   |-- dataset_loader.py
|   |   |   |-- evaluator.py
|   |   |   |-- metrics.py
|   |   |   `-- website_corpus.py
|   |   |-- network/
|   |   |   |-- __init__.py
|   |   |   |-- availability_checker.py
|   |   |   |-- dns_checker.py
|   |   |   |-- filter.py
|   |   |   `-- network_policy.py
|   |   |-- reports/
|   |   |   |-- __init__.py
|   |   |   |-- csv_report.py
|   |   |   |-- html_report.py
|   |   |   |-- json_report.py
|   |   |   |-- narrative_report.py
|   |   |   `-- report_builder.py
|   |   |-- scoring/
|   |   |   |-- __init__.py
|   |   |   `-- risk_scorer.py
|   |   |-- storage/
|   |   |   |-- __init__.py
|   |   |   |-- database.py
|   |   |   |-- models.py
|   |   |   `-- scan_cleanup.py
|   |   `-- web/
|   |       |-- __init__.py
|   |       |-- app.py
|   |       `-- static/
|   |           |-- app.js
|   |           |-- details.js
|   |           |-- index.html
|   |           |-- details.html
|   |           `-- style.css
|   `-- brandguard.egg-info/
|       |-- PKG-INFO
|       |-- SOURCES.txt
|       |-- dependency_links.txt
|       |-- entry_points.txt
|       |-- requires.txt
|       `-- top_level.txt
|
```
