# Agentic Patrimonial Bot

A Python 3.11 bot that reads **212,317 company SIRENs** from 18 regional Excel files (SIRENE/INSEE 2026, 10–249 employees), scrapes full company data from [pappers.fr](https://www.pappers.fr) using Scrapling's StealthyFetcher (Cloudflare bypass), and stores everything in a Neo4j graph database running in Docker.

Designed for **~6–10 days of unattended scraping**. Fully resumable — restart at any time and it picks up where it left off.

---

## Prerequisites

- **Python 3.11** (`/opt/homebrew/bin/python3.11` on macOS Apple Silicon)
- **Docker Desktop** (for Neo4j)
- **~50 GB free disk** (Neo4j data + CSV exports)
- **Git** with submodule support

---

## Installation

### 1. Clone the repository

```bash
git clone --recurse-submodules https://github.com/Usyonbot/agentic-patrimonial-bot.git
cd agentic-patrimonial-bot
```

If you already cloned without `--recurse-submodules`:

```bash
git submodule update --init --recursive
```

### 2. Install Python dependencies

```bash
python3.11 -m pip install -r requirements.txt
```

> `requirements.txt` installs: `scrapling[all]==0.4.8`, `neo4j==5.27.0`, `openpyxl==3.1.5`, `tqdm==4.67.1`

### 3. Start Neo4j (Docker)

```bash
docker compose -f neo4j/docker-compose.yml up -d
```

Wait ~15 seconds for the database to initialize, then apply the schema:

```bash
docker exec -i neo4j cypher-shell -u neo4j -p patrimonial2026 < neo4j/schema.cypher
```

---

## Running the scraper

### Load the queue and start scraping

```bash
python3.11 -m scraper.main \
  --data-dir data/ \
  --queue queue.db \
  --workers 3
```

Options:

| Flag | Default | Description |
|---|---|---|
| `--data-dir` | `data/` | Directory containing the 18 `.xlsx` files |
| `--queue` | `queue.db` | SQLite checkpoint file (created if not exists) |
| `--workers` | `3` | Number of parallel browser processes |
| `--neo4j-uri` | `bolt://localhost:7687` | Neo4j Bolt URI |
| `--neo4j-user` | `neo4j` | Neo4j username |
| `--neo4j-pass` | `patrimonial2026` | Neo4j password |

The first run loads all 212,317 SIRENs into `queue.db` (takes ~1 minute), then begins scraping. Each restart skips already-completed SIRENs.

### Monitoring progress

The scraper prints a live progress bar via `tqdm`:

```
✓ 300474574 — 1317 NOTAIRES — Palaiseau — 4 dirigeants
✗ 300599001 — not found on Pappers
⚠ 300511904 — ERROR: timeout
 62,341 / 212,317 [████████░░░░░░░░░░░░] 29.4% | 4 company/s | ETA: 41h 22m
```

To check queue status directly:

```bash
python3.11 -c "
from scraper.loader import queue_stats
print(queue_stats('queue.db'))
"
```

---

## Exporting to CSV

Once scraping is complete (or at any intermediate point), export one CSV file per region:

```bash
python3.11 -m scraper.export --output-dir exports/
```

Options:

| Flag | Default | Description |
|---|---|---|
| `--output-dir` | `exports/` | Output directory for CSV files |
| `--neo4j-uri` | `bolt://localhost:7687` | Neo4j Bolt URI |
| `--neo4j-user` | `neo4j` | Neo4j username |
| `--neo4j-pass` | `patrimonial2026` | Neo4j password |

Each CSV contains: region, département, SIREN, company name, status, legal form, address, phone, email, website, APE code, sector, headcount bracket, revenue, net income, share capital, creation date, VAT number, managers, scrape timestamp.

---

## Neo4j Browser

Access the graph database UI at **http://localhost:7474**

- **Username:** `neo4j`
- **Password:** `patrimonial2026`

### Graph schema

```
(:Company)-[:LOCATED_IN]->(:Region)
(:Company)-[:IN_DEPARTEMENT]->(:Departement)
(:Company)-[:OPERATES_IN]->(:Sector)
(:Dirigeant)-[:MANAGES]->(:Company)
(:Departement)-[:PART_OF]->(:Region)
```

### Sample Cypher queries

**1. Find managers running companies in multiple regions (cross-regional portfolios)**

```cypher
MATCH (d:Dirigeant)-[:MANAGES]->(c:Company)-[:LOCATED_IN]->(r:Region)
WITH d, collect(DISTINCT r.nom) AS regions
WHERE size(regions) > 1
RETURN d.nom_complet, regions
ORDER BY size(regions) DESC
```

**2. All SMEs in a sector with revenue above 1M€**

```cypher
MATCH (c:Company {categorie: "PME"})-[:OPERATES_IN]->(s:Sector)
WHERE c.chiffre_affaires > 1000000
RETURN c.nom_entreprise, c.ville, c.chiffre_affaires, s.nom
ORDER BY c.chiffre_affaires DESC
```

**3. Companies with no phone or email (prioritize manual outreach)**

```cypher
MATCH (c:Company)
WHERE c.telephone IS NULL AND c.email IS NULL AND c.statut = 'Active'
RETURN c.siren, c.nom_entreprise, c.ville, c.chiffre_affaires
ORDER BY c.chiffre_affaires DESC
```

---

## Migration to Neo4j Aura (cloud sharing)

When ready to share the database with associates:

```bash
# 1. Dump local Neo4j
docker exec neo4j neo4j-admin database dump neo4j --to-path=/backups/

# 2. Upload via Aura console or restore with neo4j-admin
#    See: https://neo4j.com/docs/aura/import/
```

---

## Runtime estimate

| Config | Time |
|---|---|
| 3 workers × 212,317 SIRENs × ~5s/page | ~6–10 days |
| 5 workers (faster but more risk of rate limiting) | ~4–6 days |

The bot includes exponential backoff on HTTP 429/503 responses and marks 404s as `not_found` without retrying.

---

## Development & testing

Install dev dependencies:

```bash
python3.11 -m pip install -r requirements-dev.txt
```

Run tests (excluding Neo4j-dependent tests):

```bash
python3.11 -m pytest tests/ -v --ignore=tests/test_writer.py
```

`test_writer.py` requires a live Neo4j instance (Docker running). Run it separately when the container is up:

```bash
python3.11 -m pytest tests/test_writer.py -v
```

---

## Project structure

```
agentic-patrimonial-bot/
├── Scrapling/              # D4Vinci/Scrapling submodule (StealthyFetcher)
├── scraper/
│   ├── main.py             # CLI entry point, multiprocessing.Pool
│   ├── loader.py           # Excel → SQLite queue
│   ├── fetcher.py          # StealthyFetcher wrapper
│   ├── parser.py           # HTML → structured dict
│   ├── writer.py           # Neo4j MERGE upserts
│   └── export.py           # Neo4j → CSV per region
├── neo4j/
│   ├── docker-compose.yml  # Neo4j 5, ports 7474/7687
│   └── schema.cypher       # constraints + indexes
├── tests/
│   ├── fixtures/sample_page.html
│   ├── test_loader.py
│   ├── test_parser.py
│   ├── test_fetcher.py
│   └── test_writer.py      # requires live Neo4j
├── data/                   # 18 Excel files (all French regions)
├── exports/                # gitignored — regenerate with scraper.export
├── requirements.txt
└── requirements-dev.txt
```
