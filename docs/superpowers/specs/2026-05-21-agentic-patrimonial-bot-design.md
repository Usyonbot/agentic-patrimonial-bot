# Agentic Patrimonial Bot — Design Spec

**Date:** 2026-05-21
**Status:** Approved

---

## Overview

A Python bot that reads 212,317 company SIRENs from 18 regional Excel files (source: SIRENE/INSEE 2026, filtered for 10–249 employees), scrapes full company data from pappers.fr using Scrapling's StealthyFetcher (Cloudflare bypass), and stores everything in a Neo4j graph database running in Docker. The GitHub repository hosts all code, schema, data files, and CSV exports. The database is designed for later migration to Neo4j Aura (cloud) for sharing with associates.

---

## Architecture

```
18 × Excel files (by region)
        ↓
   queue.db (SQLite checkpoint — pending / done / not_found)
        ↓
   Scraper bot (Python 3.11, Scrapling StealthyFetcher)
   - 3–5 async workers
   - ~3–5s per page
   - Rate limiting + exponential backoff on errors
   - Resumable at any point
        ↓
   pappers.fr/entreprise/{siren}  (bypasses Cloudflare via Patchright stealth)
        ↓
   Neo4j (Docker) — graph database
        ↓
   exports/ — CSV dumps per region (for sharing)
        ↓
   [Later] Neo4j Aura (cloud) — one-command migration
```

---

## Scraper Design

### Library
**Scrapling** (`github.com/D4Vinci/Scrapling`) — `StealthyFetcher` class.
- Uses Patchright (patched Playwright Chromium) with real browser fingerprints
- Bypasses Cloudflare bot protection on pappers.fr ✓ (tested live: 200 OK)
- Python 3.11 required

### Pipeline

1. **LOAD** — Read all 18 Excel files → extract (SIREN, région, département, catégorie, code_ape, tranche_effectifs) → deduplicate → write to `queue.db` with status `pending`
2. **FETCH** — Process pool (3–5 workers via `multiprocessing.Pool`) fetches `pappers.fr/entreprise/{siren}`. StealthyFetcher is blocking (launches one browser per call), so true concurrency requires separate processes, not async coroutines. Random 1–3s delay between requests per worker. On 429/503 → exponential backoff. On 404 → mark `not_found`.
3. **PARSE** — Extract all fields using CSS selectors. Missing fields stored as `null`.
4. **WRITE** — Upsert into Neo4j via bolt driver. Merge nodes by SIREN (idempotent). Mark SIREN as `done` in `queue.db`.
5. **RESUME** — On restart, only `pending` SIRENs are processed. Safe to stop and restart at any time.

### Runtime estimate
- 212,317 companies × ~3–5s per page ÷ 3–5 workers = **~6–10 days** unattended

### Progress output
```
[14:32:11] ████████░░░░░░░░░░░░ 62,341 / 212,317 (29.4%) | 4 workers | 1.2 req/s | ETA: 41h 22m
[14:32:11] ✓ 300474574 — 1317 NOTAIRES — Palaiseau — 4 dirigeants
[14:32:12] ⚠ 300511904 — rate limited, retry in 4s
[14:32:16] ✗ 300599001 — not found on Pappers
```

---

## Data Extracted Per Company

### Contact fields (from pappers.fr)
| Field | Description |
|---|---|
| `nom_entreprise` | Company name |
| `siren` | SIREN number (primary key) |
| `siret_siege` | SIRET of main establishment |
| `telephone` | Phone number (when listed) |
| `email` | Email address (when listed) |
| `site_web` | Website URL (when listed) |
| `adresse_siege` | Full address of headquarters |
| `code_postal` | Postal code |
| `ville` | City |
| `forme_juridique` | Legal form (SAS, SARL, SA…) |
| `capital_social` | Share capital (€) |
| `tva_intracommunautaire` | VAT number |
| `date_creation` | Company creation date |
| `statut` | Active / Fermée |
| `code_ape` | APE/NAF activity code |
| `secteur_activite` | Sector name |
| `tranche_effectifs` | Headcount bracket |
| `chiffre_affaires` | Revenue (latest year) |
| `resultat_net` | Net income (latest year) |
| `marge_brute` | Gross margin |
| `ebitda` | EBITDA |
| `annee_bilan` | Year of financial statements |
| `scraped_at` | Timestamp of scraping |

### Dirigeants (one node per person, shared across companies)
| Field | Description |
|---|---|
| `nom_complet` | Full name |
| `prenom` | First name |
| `nom` | Last name |
| `role` | PDG, DG, Président… |
| `date_prise_poste` | Start date of mandate |
| `date_naissance` | Date of birth |
| `nationalite` | Nationality |

---

## Neo4j Graph Schema

### Nodes
- `(:Company)` — all company + contact + financial data, keyed by `siren`
- `(:Dirigeant)` — unique per person (dedup key: `nom_complet` + `date_naissance`; if `date_naissance` is missing, fall back to `nom_complet` only), shared across multiple Company nodes
- `(:Region)` — `nom`, `code_region`
- `(:Departement)` — `nom`, `code_dep`
- `(:Sector)` — `nom`, `code_ape`

### Relationships
```
(:Company)-[:LOCATED_IN]->(:Region)
(:Company)-[:IN_DEPARTEMENT]->(:Departement)
(:Company)-[:OPERATES_IN]->(:Sector)
(:Dirigeant)-[:MANAGES {role, since}]->(:Company)
(:Departement)-[:PART_OF]->(:Region)
```

### Key graph queries enabled
```cypher
// Find dirigeants managing companies in multiple regions
MATCH (d:Dirigeant)-[:MANAGES]->(c:Company)-[:LOCATED_IN]->(r:Region)
WITH d, collect(DISTINCT r.nom) AS regions
WHERE size(regions) > 1
RETURN d, regions

// All PMEs in a sector with revenue > 1M€
MATCH (c:Company {categorie: "PME"})-[:OPERATES_IN]->(s:Sector)
WHERE c.chiffre_affaires > 1000000
RETURN c ORDER BY c.chiffre_affaires DESC

// Companies with no phone or email (prioritize manual outreach)
MATCH (c:Company)
WHERE c.telephone IS NULL AND c.email IS NULL
RETURN c
```

---

## Repository Structure

```
agentic-patrimonial-bot/
├── Scrapling/              # D4Vinci/Scrapling — stealth scraper library
├── scraper/
│   ├── main.py             # entry point, worker orchestration
│   ├── loader.py           # reads Excel files → queue.db
│   ├── fetcher.py          # StealthyFetcher wrapper
│   ├── parser.py           # CSS selectors → structured dict
│   └── writer.py           # Neo4j upsert logic
├── neo4j/
│   ├── docker-compose.yml  # Neo4j 5.x container
│   └── schema.cypher       # constraints + indexes
├── data/                   # 18 Excel files (all French regions)
├── exports/                # CSV dumps per region — gitignored (too large for GitHub); regenerated on demand via `python scraper/export.py`
├── queue.db                # checkpoint (gitignored)
├── requirements.txt
└── README.md
```

---

## Docker Setup

```yaml
# neo4j/docker-compose.yml
services:
  neo4j:
    image: neo4j:5
    ports:
      - "7474:7474"   # browser UI
      - "7687:7687"   # bolt
    environment:
      NEO4J_AUTH: neo4j/patrimonial2026
    volumes:
      - neo4j_data:/data
volumes:
  neo4j_data:
```

Start with: `docker compose -f neo4j/docker-compose.yml up -d`

---

## Migration to Cloud (later)

When ready to share with associates:
```bash
# Dump local Neo4j
docker exec neo4j neo4j-admin database dump neo4j --to-path=/backups/

# Restore to Neo4j Aura
# Upload dump via Aura console or neo4j-admin restore
```

---

## Out of Scope (v1)

- Associate assignment / distribution interface (manual for now)
- Email/phone enrichment from sources other than Pappers
- Automated re-scraping / change detection
- Authentication or access control on Neo4j Aura
