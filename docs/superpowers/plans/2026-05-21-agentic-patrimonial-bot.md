# Agentic Patrimonial Bot Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a bot that reads 212,317 company SIRENs from 18 regional Excel files, scrapes full company data from pappers.fr using Scrapling's StealthyFetcher (Cloudflare bypass), and stores everything in a local Neo4j graph database.

**Architecture:** A Python 3.11 process pool reads from a SQLite checkpoint queue, fetches each SIREN's Pappers page, parses HTML into structured data, and upserts nodes/relationships into Neo4j. The queue tracks scraping progress so the bot can be stopped and resumed at any time.

**Tech Stack:** Python 3.11, Scrapling (StealthyFetcher), Neo4j 5 (Docker), neo4j Python driver, openpyxl, SQLite (stdlib), tqdm (progress bar)

---

## File Map

```
agentic-patrimonial-bot/
├── scraper/
│   ├── __init__.py          # empty
│   ├── loader.py            # reads Excel files → queue.db
│   ├── fetcher.py           # StealthyFetcher wrapper with retry
│   ├── parser.py            # HTML page → structured dict
│   ├── writer.py            # Neo4j upsert logic
│   ├── export.py            # CSV dumps per region from Neo4j
│   └── main.py              # entry point — process pool + progress
├── neo4j/
│   ├── docker-compose.yml   # Neo4j 5 container
│   └── schema.cypher        # constraints + indexes
├── tests/
│   ├── test_parser.py       # unit tests for parser.py
│   ├── test_loader.py       # unit tests for loader.py
│   ├── test_writer.py       # unit tests for writer.py
│   └── fixtures/
│       └── sample_page.html # saved Pappers page for offline tests
├── data/                    # 18 Excel files (copy here before running)
├── exports/                 # gitignored — CSV dumps generated on demand
├── queue.db                 # gitignored — SQLite checkpoint
├── requirements.txt
├── .gitignore
└── README.md
```

---

## Task 1: Project scaffolding

**Files:**
- Create: `requirements.txt`
- Create: `.gitignore`
- Create: `scraper/__init__.py`
- Create: `tests/__init__.py`
- Create: `tests/fixtures/` (directory)

- [ ] **Step 1: Create requirements.txt**

```
scrapling[all]==0.4.8
neo4j==5.27.0
openpyxl==3.1.5
tqdm==4.67.1
pytest==8.3.5
```

- [ ] **Step 2: Create .gitignore**

```
queue.db
exports/
.env
__pycache__/
*.pyc
.pytest_cache/
```

- [ ] **Step 3: Create empty `scraper/__init__.py` and `tests/__init__.py`**

Both files are empty. Just `touch` them.

- [ ] **Step 4: Install dependencies**

Run: `python3.11 -m pip install -r requirements.txt`
Expected: "Successfully installed" (or "already satisfied" for scrapling which is already installed)

- [ ] **Step 5: Create tests/fixtures directory**

```bash
mkdir -p tests/fixtures
```

- [ ] **Step 6: Save a live Pappers page as fixture for offline tests**

```python
# Run once to save fixture:
from scrapling.fetchers import StealthyFetcher
page = StealthyFetcher.fetch('https://www.pappers.fr/entreprise/300474574', headless=True, network_idle=True)
with open('tests/fixtures/sample_page.html', 'w', encoding='utf-8') as f:
    f.write(page.html_content)
print("Saved fixture")
```

Run: `python3.11 -c "<above code>"`
Expected: `Saved fixture`

- [ ] **Step 7: Commit**

```bash
git add requirements.txt .gitignore scraper/__init__.py tests/__init__.py tests/fixtures/sample_page.html
git commit -m "chore: project scaffolding, deps, test fixture"
```

---

## Task 2: Neo4j Docker setup + schema

**Files:**
- Create: `neo4j/docker-compose.yml`
- Create: `neo4j/schema.cypher`

- [ ] **Step 1: Create docker-compose.yml**

```yaml
# neo4j/docker-compose.yml
services:
  neo4j:
    image: neo4j:5
    container_name: patrimonial_neo4j
    ports:
      - "7474:7474"
      - "7687:7687"
    environment:
      NEO4J_AUTH: neo4j/patrimonial2026
      NEO4J_PLUGINS: '["apoc"]'
    volumes:
      - neo4j_data:/data
volumes:
  neo4j_data:
```

- [ ] **Step 2: Create schema.cypher**

```cypher
// neo4j/schema.cypher
// Run once after starting Neo4j to create constraints and indexes

CREATE CONSTRAINT company_siren IF NOT EXISTS
FOR (c:Company) REQUIRE c.siren IS UNIQUE;

CREATE CONSTRAINT region_nom IF NOT EXISTS
FOR (r:Region) REQUIRE r.nom IS UNIQUE;

CREATE CONSTRAINT departement_code IF NOT EXISTS
FOR (d:Departement) REQUIRE d.code_dep IS UNIQUE;

CREATE CONSTRAINT sector_code IF NOT EXISTS
FOR (s:Sector) REQUIRE s.code_ape IS UNIQUE;

CREATE INDEX dirigeant_key IF NOT EXISTS
FOR (d:Dirigeant) ON (d.nom_complet, d.date_naissance_approx);
```

- [ ] **Step 3: Start Neo4j**

```bash
docker compose -f neo4j/docker-compose.yml up -d
```

Expected: `Container patrimonial_neo4j  Started`

- [ ] **Step 4: Wait for Neo4j to be ready, then apply schema**

```bash
sleep 20
docker exec patrimonial_neo4j cypher-shell -u neo4j -p patrimonial2026 --file /dev/stdin < neo4j/schema.cypher
```

Expected: no errors (warnings about IF NOT EXISTS are fine)

- [ ] **Step 5: Verify Neo4j is accessible**

Open `http://localhost:7474` in browser. Login with `neo4j` / `patrimonial2026`. You should see the Neo4j browser.

- [ ] **Step 6: Commit**

```bash
git add neo4j/
git commit -m "feat: Neo4j Docker setup + graph schema constraints"
```

---

## Task 3: Loader — Excel files → queue.db

**Files:**
- Create: `scraper/loader.py`
- Create: `tests/test_loader.py`

- [ ] **Step 1: Write failing tests**

```python
# tests/test_loader.py
import sqlite3
import tempfile
import os
from scraper.loader import init_queue, load_excel_files, get_pending_sirens

def test_init_queue_creates_table(tmp_path):
    db_path = str(tmp_path / "test.db")
    init_queue(db_path)
    conn = sqlite3.connect(db_path)
    cursor = conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='queue'")
    assert cursor.fetchone() is not None
    conn.close()

def test_get_pending_returns_pending_only(tmp_path):
    db_path = str(tmp_path / "test.db")
    init_queue(db_path)
    conn = sqlite3.connect(db_path)
    conn.execute("INSERT INTO queue VALUES ('111111111', 'pending', 'Île-de-France', 'Paris', 'PME', '69.10Z', '20-49 salariés')")
    conn.execute("INSERT INTO queue VALUES ('222222222', 'done', 'Île-de-France', 'Paris', 'PME', '69.10Z', '20-49 salariés')")
    conn.commit()
    conn.close()
    pending = get_pending_sirens(db_path)
    assert len(pending) == 1
    assert pending[0]['siren'] == '111111111'

def test_load_excel_files_deduplicates(tmp_path):
    """Two rows with same SIREN → only one entry in queue."""
    import openpyxl
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(['Region', 'Département', 'SIREN', 'Catégorie', 'Forme juridique', 'Code APE', 'Secteur activité', 'Tranche effectifs', 'Code dép.', 'Code région', 'Statut prospect'])
    ws.append(['Île-de-France', 'Paris', 300474574, 'PME', 'SAS', '69.10Z', 'Services', '20-49 salariés', '75', 11, None])
    ws.append(['Île-de-France', 'Paris', 300474574, 'PME', 'SAS', '69.10Z', 'Services', '20-49 salariés', '75', 11, None])
    xls_path = str(tmp_path / "test.xlsx")
    wb.save(xls_path)
    db_path = str(tmp_path / "test.db")
    load_excel_files([xls_path], db_path)
    pending = get_pending_sirens(db_path)
    assert len(pending) == 1
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
python3.11 -m pytest tests/test_loader.py -v
```

Expected: `FAILED` with `ModuleNotFoundError: No module named 'scraper.loader'`

- [ ] **Step 3: Implement scraper/loader.py**

```python
# scraper/loader.py
import sqlite3
import openpyxl
from typing import List, Dict

QUEUE_SCHEMA = """
CREATE TABLE IF NOT EXISTS queue (
    siren TEXT PRIMARY KEY,
    status TEXT NOT NULL DEFAULT 'pending',
    region TEXT,
    departement TEXT,
    categorie TEXT,
    code_ape TEXT,
    tranche_effectifs TEXT
)
"""


def init_queue(db_path: str) -> None:
    conn = sqlite3.connect(db_path)
    conn.execute(QUEUE_SCHEMA)
    conn.commit()
    conn.close()


def load_excel_files(paths: List[str], db_path: str) -> int:
    """Read all Excel files, insert SIRENs into queue (skip duplicates). Returns count inserted."""
    init_queue(db_path)
    conn = sqlite3.connect(db_path)
    inserted = 0
    for path in paths:
        wb = openpyxl.load_workbook(path, read_only=True)
        ws = wb.active
        header_row = None
        for row in ws.iter_rows(values_only=True):
            if header_row is None:
                if row[0] == 'Région':
                    header_row = row
                continue
            siren = str(row[2]).strip().replace(' ', '') if row[2] else None
            if not siren or not siren.isdigit():
                continue
            try:
                conn.execute(
                    "INSERT OR IGNORE INTO queue (siren, status, region, departement, categorie, code_ape, tranche_effectifs) VALUES (?,?,?,?,?,?,?)",
                    (siren, 'pending', str(row[0] or ''), str(row[1] or ''), str(row[3] or ''), str(row[5] or ''), str(row[7] or ''))
                )
                inserted += conn.execute("SELECT changes()").fetchone()[0]
            except Exception:
                pass
        wb.close()
    conn.commit()
    conn.close()
    return inserted


def get_pending_sirens(db_path: str) -> List[Dict]:
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    rows = conn.execute("SELECT * FROM queue WHERE status = 'pending'").fetchall()
    conn.close()
    return [dict(r) for r in rows]


def mark_done(db_path: str, siren: str) -> None:
    conn = sqlite3.connect(db_path)
    conn.execute("UPDATE queue SET status='done' WHERE siren=?", (siren,))
    conn.commit()
    conn.close()


def mark_not_found(db_path: str, siren: str) -> None:
    conn = sqlite3.connect(db_path)
    conn.execute("UPDATE queue SET status='not_found' WHERE siren=?", (siren,))
    conn.commit()
    conn.close()


def queue_stats(db_path: str) -> Dict:
    conn = sqlite3.connect(db_path)
    rows = conn.execute("SELECT status, COUNT(*) FROM queue GROUP BY status").fetchall()
    conn.close()
    return {r[0]: r[1] for r in rows}
```

- [ ] **Step 4: Run tests to verify they pass**

```bash
python3.11 -m pytest tests/test_loader.py -v
```

Expected: `3 passed`

- [ ] **Step 5: Commit**

```bash
git add scraper/loader.py tests/test_loader.py
git commit -m "feat: queue loader — Excel files to SQLite checkpoint"
```

---

## Task 4: Parser — HTML page → structured dict

**Files:**
- Create: `scraper/parser.py`
- Create: `tests/test_parser.py`

- [ ] **Step 1: Write failing tests**

```python
# tests/test_parser.py
from scrapling import Adaptor
from scraper.parser import parse_company_page

def get_fixture_page():
    with open('tests/fixtures/sample_page.html', 'r', encoding='utf-8') as f:
        html = f.read()
    return Adaptor(html, url='https://www.pappers.fr/entreprise/300474574')

def test_parse_returns_company_name():
    page = get_fixture_page()
    result = parse_company_page(page, '300474574')
    assert result['nom_entreprise'] == '1317 NOTAIRES'

def test_parse_returns_siren():
    page = get_fixture_page()
    result = parse_company_page(page, '300474574')
    assert result['siren'] == '300474574'

def test_parse_returns_address():
    page = get_fixture_page()
    result = parse_company_page(page, '300474574')
    assert '91120' in result['adresse_siege']

def test_parse_returns_dirigeants_list():
    page = get_fixture_page()
    result = parse_company_page(page, '300474574')
    assert isinstance(result['dirigeants'], list)
    assert len(result['dirigeants']) >= 1
    assert 'nom_complet' in result['dirigeants'][0]

def test_parse_returns_chiffre_affaires():
    page = get_fixture_page()
    result = parse_company_page(page, '300474574')
    # 1.02M → 1020000
    assert result['chiffre_affaires'] == 1020000.0

def test_parse_null_for_locked_contact():
    """Phone/email are behind Pappers login — should be None."""
    page = get_fixture_page()
    result = parse_company_page(page, '300474574')
    assert result['telephone'] is None
    assert result['email'] is None
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
python3.11 -m pytest tests/test_parser.py -v
```

Expected: `FAILED` with `ModuleNotFoundError: No module named 'scraper.parser'`

- [ ] **Step 3: Implement scraper/parser.py**

```python
# scraper/parser.py
import re
from datetime import datetime
from typing import Dict, Any, Optional, List


def _parse_french_number(value: str) -> Optional[float]:
    """Convert '1,02M' → 1020000.0, '94,9K' → 94900.0, '476 136,00 €' → 476136.0"""
    if not value:
        return None
    value = value.strip().replace('\xa0', '').replace(' ', '')
    multiplier = 1.0
    if value.endswith('M'):
        multiplier = 1_000_000
        value = value[:-1]
    elif value.endswith('K'):
        multiplier = 1_000
        value = value[:-1]
    value = value.replace('€', '').replace('%', '').strip()
    value = value.replace(',', '.')
    try:
        return float(value) * multiplier
    except ValueError:
        return None


def _build_table_dict(page) -> Dict[str, str]:
    """Parse all <table tr> into {label: value} dict."""
    result = {}
    for row in page.css('table tr'):
        cells = [t.strip() for t in row.css('::text').getall() if t.strip()]
        if len(cells) >= 2:
            key = cells[0].rstrip(':').strip()
            result[key] = cells[1]
    return result


def _locked(value: str) -> bool:
    return 'connectés' in value or 'connecté' in value or 'Non disponible' in value


def _parse_dirigeants(page) -> List[Dict]:
    seen_hrefs = set()
    dirigeants = []
    for a in page.css('a[href*="dirigeant"]'):
        href = a.attrib.get('href', '')
        if not href or href in seen_hrefs:
            continue
        seen_hrefs.add(href)
        nom_complet = a.css('::text').get('').strip()
        if not nom_complet:
            continue
        # href format: /dirigeant/prenom_nom_YYYY-MM
        parts = href.rstrip('/').split('/')[-1].split('_')
        date_naissance_approx = None
        if parts and re.match(r'\d{4}-\d{2}', parts[-1]):
            date_naissance_approx = parts[-1]
        dirigeants.append({
            'nom_complet': nom_complet,
            'href': href,
            'date_naissance_approx': date_naissance_approx,
        })
    return dirigeants


def parse_company_page(page, siren: str) -> Dict[str, Any]:
    """Extract all fields from a Pappers company page. Returns structured dict."""
    tbl = _build_table_dict(page)

    nom = page.css('h1::text').get('').strip()

    # Status from siren badge
    status_els = page.css('[class*="siren"]')
    statut = None
    for el in status_els:
        texts = [t.strip() for t in el.css('::text').getall() if t.strip()]
        for t in texts:
            if t in ('Active', 'Fermée', 'En liquidation', 'En procédure collective'):
                statut = t
                break

    # Address
    adresse = tbl.get('Adresse', '')
    adresse_complete = tbl.get('Adresse complète', adresse)
    code_postal = None
    ville = None
    cp_match = re.search(r'\b(\d{5})\s+(.+)$', adresse_complete)
    if cp_match:
        code_postal = cp_match.group(1)
        ville = cp_match.group(2).strip()

    # Contact (locked behind login)
    tel_raw = tbl.get('Téléphone', '')
    email_raw = tbl.get('Email', '')
    site_raw = tbl.get('Site internet', '')
    telephone = None if _locked(tel_raw) else tel_raw or None
    email = None if _locked(email_raw) else email_raw or None
    site_web = None if _locked(site_raw) or site_raw == 'Non disponible' else site_raw or None

    # Financials
    chiffre_affaires = _parse_french_number(tbl.get("Chiffre d'affaires (€)", ''))
    resultat_net = _parse_french_number(tbl.get('Résultat net (€)', ''))
    marge_brute = _parse_french_number(tbl.get('Marge brute (€)', ''))
    ebitda = _parse_french_number(tbl.get('EBITDA - EBE (€)', ''))
    capital_raw = tbl.get('Capital social', '')
    capital_social = _parse_french_number(capital_raw)

    # Effectifs
    effectif_raw = tbl.get('Effectif', tbl.get('Effectifs', ''))
    effectifs = None
    try:
        effectifs = int(effectif_raw.replace(' ', ''))
    except (ValueError, AttributeError):
        pass

    # Annee bilan — look for year in 'Performance' row context
    annee_bilan = None
    for row in page.css('table tr'):
        cells = [t.strip() for t in row.css('::text').getall() if t.strip()]
        if cells and cells[0] == 'Performance' and len(cells) >= 2:
            for c in cells[1:]:
                if re.match(r'^\d{4}$', c):
                    annee_bilan = int(c)
                    break

    return {
        'siren': siren,
        'nom_entreprise': nom,
        'statut': statut,
        'adresse_siege': adresse_complete,
        'code_postal': code_postal,
        'ville': ville,
        'telephone': telephone,
        'email': email,
        'site_web': site_web,
        'forme_juridique': tbl.get('Forme juridique'),
        'capital_social': capital_social,
        'siret_siege': tbl.get('SIRET (siège)', '').replace(' ', '') or None,
        'tva_intracommunautaire': tbl.get('Numéro de TVA'),
        'date_creation': tbl.get('Création'),
        'code_ape': tbl.get('Code NAF ou APE', '').split()[0] if tbl.get('Code NAF ou APE') else None,
        'secteur_activite': tbl.get('Activité principale déclarée', tbl.get('Activité')),
        'chiffre_affaires': chiffre_affaires,
        'resultat_net': resultat_net,
        'marge_brute': marge_brute,
        'ebitda': ebitda,
        'annee_bilan': annee_bilan,
        'effectifs': effectifs,
        'dirigeants': _parse_dirigeants(page),
        'scraped_at': datetime.utcnow().isoformat(),
    }
```

- [ ] **Step 4: Run tests to verify they pass**

```bash
python3.11 -m pytest tests/test_parser.py -v
```

Expected: `6 passed`

- [ ] **Step 5: Commit**

```bash
git add scraper/parser.py tests/test_parser.py
git commit -m "feat: Pappers HTML parser with CSS selectors and French number parsing"
```

---

## Task 5: Writer — Neo4j upsert

**Files:**
- Create: `scraper/writer.py`
- Create: `tests/test_writer.py`

- [ ] **Step 1: Write failing tests**

```python
# tests/test_writer.py
# Note: these tests require Neo4j to be running (docker compose up -d)
import pytest
from neo4j import GraphDatabase
from scraper.writer import Neo4jWriter

NEO4J_URI = "bolt://localhost:7687"
NEO4J_USER = "neo4j"
NEO4J_PASS = "patrimonial2026"

@pytest.fixture
def writer():
    w = Neo4jWriter(NEO4J_URI, NEO4J_USER, NEO4J_PASS)
    yield w
    # cleanup: delete test company
    with w.driver.session() as s:
        s.run("MATCH (c:Company {siren: 'TEST999999'}) DETACH DELETE c")
        s.run("MATCH (r:Region {nom: 'TestRegion'}) DETACH DELETE r")
    w.close()

def test_upsert_company_creates_node(writer):
    data = {
        'siren': 'TEST999999',
        'nom_entreprise': 'TEST COMPANY SAS',
        'statut': 'Active',
        'adresse_siege': '1 RUE TEST 75001 PARIS',
        'code_postal': '75001',
        'ville': 'PARIS',
        'telephone': None,
        'email': None,
        'site_web': None,
        'forme_juridique': 'SAS',
        'capital_social': 10000.0,
        'siret_siege': 'TEST99999900001',
        'tva_intracommunautaire': 'FR00999999999',
        'date_creation': '01/01/2020',
        'code_ape': '69.10Z',
        'secteur_activite': 'Services professionnels',
        'chiffre_affaires': 500000.0,
        'resultat_net': 50000.0,
        'marge_brute': None,
        'ebitda': None,
        'annee_bilan': 2023,
        'effectifs': 25,
        'dirigeants': [{'nom_complet': 'Test Dirigeant', 'href': '/dirigeant/test_1980-01', 'date_naissance_approx': '1980-01'}],
        'scraped_at': '2026-05-21T10:00:00',
    }
    meta = {'region': 'TestRegion', 'departement': 'TestDep', 'categorie': 'PME'}
    writer.upsert_company(data, meta)

    with writer.driver.session() as s:
        result = s.run("MATCH (c:Company {siren: 'TEST999999'}) RETURN c.nom_entreprise AS nom").single()
    assert result['nom'] == 'TEST COMPANY SAS'

def test_upsert_is_idempotent(writer):
    """Running upsert twice with same SIREN should not create duplicate nodes."""
    data = {
        'siren': 'TEST999999',
        'nom_entreprise': 'TEST COMPANY SAS',
        'statut': 'Active',
        'adresse_siege': '', 'code_postal': None, 'ville': None,
        'telephone': None, 'email': None, 'site_web': None,
        'forme_juridique': 'SAS', 'capital_social': None,
        'siret_siege': None, 'tva_intracommunautaire': None,
        'date_creation': None, 'code_ape': '69.10Z',
        'secteur_activite': 'Services', 'chiffre_affaires': None,
        'resultat_net': None, 'marge_brute': None, 'ebitda': None,
        'annee_bilan': None, 'effectifs': None, 'dirigeants': [],
        'scraped_at': '2026-05-21T10:00:00',
    }
    meta = {'region': 'TestRegion', 'departement': 'TestDep', 'categorie': 'PME'}
    writer.upsert_company(data, meta)
    writer.upsert_company(data, meta)

    with writer.driver.session() as s:
        count = s.run("MATCH (c:Company {siren: 'TEST999999'}) RETURN count(c) AS n").single()['n']
    assert count == 1
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
python3.11 -m pytest tests/test_writer.py -v
```

Expected: `FAILED` with `ModuleNotFoundError: No module named 'scraper.writer'`

- [ ] **Step 3: Implement scraper/writer.py**

```python
# scraper/writer.py
from typing import Dict, Any
from neo4j import GraphDatabase


class Neo4jWriter:
    def __init__(self, uri: str, user: str, password: str):
        self.driver = GraphDatabase.driver(uri, auth=(user, password))

    def close(self):
        self.driver.close()

    def upsert_company(self, data: Dict[str, Any], meta: Dict[str, str]) -> None:
        with self.driver.session() as session:
            session.execute_write(self._do_upsert, data, meta)

    @staticmethod
    def _do_upsert(tx, data: Dict[str, Any], meta: Dict[str, str]) -> None:
        # Upsert Company node
        tx.run("""
            MERGE (c:Company {siren: $siren})
            SET c.nom_entreprise = $nom_entreprise,
                c.statut = $statut,
                c.adresse_siege = $adresse_siege,
                c.code_postal = $code_postal,
                c.ville = $ville,
                c.telephone = $telephone,
                c.email = $email,
                c.site_web = $site_web,
                c.forme_juridique = $forme_juridique,
                c.capital_social = $capital_social,
                c.siret_siege = $siret_siege,
                c.tva_intracommunautaire = $tva_intracommunautaire,
                c.date_creation = $date_creation,
                c.code_ape = $code_ape,
                c.secteur_activite = $secteur_activite,
                c.chiffre_affaires = $chiffre_affaires,
                c.resultat_net = $resultat_net,
                c.marge_brute = $marge_brute,
                c.ebitda = $ebitda,
                c.annee_bilan = $annee_bilan,
                c.effectifs = $effectifs,
                c.categorie = $categorie,
                c.scraped_at = $scraped_at
        """, **data, categorie=meta.get('categorie'))

        # Upsert Region + relationship
        if meta.get('region'):
            tx.run("""
                MERGE (r:Region {nom: $region})
                WITH r
                MATCH (c:Company {siren: $siren})
                MERGE (c)-[:LOCATED_IN]->(r)
            """, region=meta['region'], siren=data['siren'])

        # Upsert Departement + relationships
        if meta.get('departement'):
            tx.run("""
                MERGE (d:Departement {nom: $dep})
                WITH d
                MATCH (c:Company {siren: $siren})
                MERGE (c)-[:IN_DEPARTEMENT]->(d)
            """, dep=meta['departement'], siren=data['siren'])
            if meta.get('region'):
                tx.run("""
                    MATCH (d:Departement {nom: $dep})
                    MATCH (r:Region {nom: $region})
                    MERGE (d)-[:PART_OF]->(r)
                """, dep=meta['departement'], region=meta['region'])

        # Upsert Sector + relationship
        if data.get('code_ape') and data.get('secteur_activite'):
            tx.run("""
                MERGE (s:Sector {code_ape: $code_ape})
                SET s.nom = $secteur_activite
                WITH s
                MATCH (c:Company {siren: $siren})
                MERGE (c)-[:OPERATES_IN]->(s)
            """, code_ape=data['code_ape'], secteur_activite=data['secteur_activite'], siren=data['siren'])

        # Upsert Dirigeant nodes + MANAGES relationships
        for d in data.get('dirigeants', []):
            tx.run("""
                MERGE (dir:Dirigeant {nom_complet: $nom_complet, date_naissance_approx: $dob})
                SET dir.href = $href
                WITH dir
                MATCH (c:Company {siren: $siren})
                MERGE (dir)-[:MANAGES]->(c)
            """, nom_complet=d['nom_complet'],
                 dob=d.get('date_naissance_approx') or '',
                 href=d.get('href', ''),
                 siren=data['siren'])
```

- [ ] **Step 4: Run tests to verify they pass**

```bash
python3.11 -m pytest tests/test_writer.py -v
```

Expected: `2 passed`

- [ ] **Step 5: Commit**

```bash
git add scraper/writer.py tests/test_writer.py
git commit -m "feat: Neo4j writer with MERGE upsert for all node types and relationships"
```

---

## Task 6: Fetcher — StealthyFetcher wrapper with retry

**Files:**
- Create: `scraper/fetcher.py`

No unit tests for this module — it makes live HTTP calls. It is integration-tested implicitly by Task 7.

- [ ] **Step 1: Implement scraper/fetcher.py**

```python
# scraper/fetcher.py
import time
import random
from typing import Optional

from scrapling.fetchers import StealthyFetcher


def fetch_pappers_page(siren: str, max_retries: int = 3):
    """
    Fetch pappers.fr/entreprise/{siren}.
    Returns Scrapling page object on success, None if not found (404), raises on persistent error.
    """
    url = f'https://www.pappers.fr/entreprise/{siren}'
    backoff = 4.0

    for attempt in range(max_retries):
        try:
            page = StealthyFetcher.fetch(url, headless=True, network_idle=True)

            if page.status == 404:
                return None

            if page.status in (429, 503):
                wait = backoff * (2 ** attempt) + random.uniform(0, 2)
                print(f'  ⚠ {siren} rate limited (HTTP {page.status}), retry in {wait:.1f}s')
                time.sleep(wait)
                continue

            if page.status == 200:
                # Random polite delay between requests
                time.sleep(random.uniform(1.0, 3.0))
                return page

            # Other unexpected status — retry
            time.sleep(backoff)

        except Exception as e:
            if attempt < max_retries - 1:
                wait = backoff * (2 ** attempt)
                print(f'  ⚠ {siren} fetch error ({e}), retry in {wait:.1f}s')
                time.sleep(wait)
            else:
                raise

    raise RuntimeError(f'Failed to fetch {siren} after {max_retries} attempts')
```

- [ ] **Step 2: Commit**

```bash
git add scraper/fetcher.py
git commit -m "feat: StealthyFetcher wrapper with exponential backoff retry"
```

---

## Task 7: Main orchestrator — process pool + progress bar

**Files:**
- Create: `scraper/main.py`

- [ ] **Step 1: Implement scraper/main.py**

```python
# scraper/main.py
"""
Usage:
  python3.11 -m scraper.main --data-dir data/ --queue queue.db --workers 4

Options:
  --data-dir    Directory containing the 18 Excel .xlsx files
  --queue       Path to SQLite checkpoint file (created if not exists)
  --workers     Number of parallel browser processes (default: 3)
  --neo4j-uri   Neo4j bolt URI (default: bolt://localhost:7687)
  --neo4j-user  Neo4j username (default: neo4j)
  --neo4j-pass  Neo4j password (default: patrimonial2026)
"""
import argparse
import glob
import multiprocessing
import sys
from tqdm import tqdm

from scraper.loader import load_excel_files, get_pending_sirens, mark_done, mark_not_found, queue_stats
from scraper.fetcher import fetch_pappers_page
from scraper.parser import parse_company_page
from scraper.writer import Neo4jWriter

NEO4J_URI = "bolt://localhost:7687"
NEO4J_USER = "neo4j"
NEO4J_PASS = "patrimonial2026"


def process_siren(args):
    """Worker function — runs in separate process."""
    row, neo4j_uri, neo4j_user, neo4j_pass, db_path = args
    siren = row['siren']
    meta = {
        'region': row.get('region', ''),
        'departement': row.get('departement', ''),
        'categorie': row.get('categorie', ''),
    }
    try:
        page = fetch_pappers_page(siren)
        if page is None:
            mark_not_found(db_path, siren)
            return f'✗ {siren} — not found'

        data = parse_company_page(page, siren)
        writer = Neo4jWriter(neo4j_uri, neo4j_user, neo4j_pass)
        writer.upsert_company(data, meta)
        writer.close()
        mark_done(db_path, siren)
        name = data.get('nom_entreprise', '')
        ville = data.get('ville', '')
        n_dir = len(data.get('dirigeants', []))
        return f'✓ {siren} — {name} — {ville} — {n_dir} dirigeants'

    except Exception as e:
        return f'⚠ {siren} — ERROR: {e}'


def main():
    parser = argparse.ArgumentParser(description='Agentic Patrimonial Bot')
    parser.add_argument('--data-dir', default='data/', help='Directory with Excel files')
    parser.add_argument('--queue', default='queue.db', help='SQLite checkpoint path')
    parser.add_argument('--workers', type=int, default=3, help='Parallel browser processes')
    parser.add_argument('--neo4j-uri', default=NEO4J_URI)
    parser.add_argument('--neo4j-user', default=NEO4J_USER)
    parser.add_argument('--neo4j-pass', default=NEO4J_PASS)
    args = parser.parse_args()

    # Load Excel files into queue (skips already-queued SIRENs)
    excel_files = glob.glob(f'{args.data_dir}/*.xlsx')
    if not excel_files:
        print(f'No .xlsx files found in {args.data_dir}/')
        sys.exit(1)

    print(f'Loading {len(excel_files)} Excel files into queue...')
    inserted = load_excel_files(excel_files, args.queue)
    stats = queue_stats(args.queue)
    total = sum(stats.values())
    pending = stats.get('pending', 0)
    done = stats.get('done', 0)
    not_found = stats.get('not_found', 0)
    print(f'Queue: {total:,} total | {pending:,} pending | {done:,} done | {not_found:,} not found')

    if pending == 0:
        print('Nothing to scrape. All SIRENs already processed.')
        sys.exit(0)

    rows = get_pending_sirens(args.queue)
    worker_args = [
        (row, args.neo4j_uri, args.neo4j_user, args.neo4j_pass, args.queue)
        for row in rows
    ]

    print(f'Starting {args.workers} workers for {pending:,} pending SIRENs...\n')

    with multiprocessing.Pool(processes=args.workers) as pool:
        with tqdm(total=pending, unit='company', dynamic_ncols=True) as pbar:
            for result in pool.imap_unordered(process_siren, worker_args, chunksize=1):
                tqdm.write(result)
                pbar.update(1)

    final_stats = queue_stats(args.queue)
    print(f'\nDone. Stats: {final_stats}')


if __name__ == '__main__':
    main()
```

- [ ] **Step 2: Copy Excel data files into data/ directory**

```bash
cp "/Users/maxime/Desktop/Fichiers Prospection Entreprises David/"*.xlsx data/
ls data/
```

Expected: 18 `.xlsx` files listed.

- [ ] **Step 3: Test run with 1 worker on a tiny subset**

```bash
# Test with just 5 SIRENs to verify end-to-end
python3.11 -c "
import sqlite3
conn = sqlite3.connect('queue_test.db')
conn.execute('''CREATE TABLE IF NOT EXISTS queue (siren TEXT PRIMARY KEY, status TEXT, region TEXT, departement TEXT, categorie TEXT, code_ape TEXT, tranche_effectifs TEXT)''')
for siren in ['300474574', '300511904', '385166440', '552032534', '662042449']:
    conn.execute('INSERT OR IGNORE INTO queue VALUES (?,?,?,?,?,?,?)', (siren, 'pending', 'Test', 'Test', 'PME', '69.10Z', '20-49'))
conn.commit()
conn.close()
print('Test queue created')
"
python3.11 -m scraper.main --queue queue_test.db --data-dir data/ --workers 1
```

Expected: 5 lines like `✓ 300474574 — 1317 NOTAIRES — PALAISEAU — 4 dirigeants`

- [ ] **Step 4: Verify data in Neo4j browser**

Open `http://localhost:7474`. Run:
```cypher
MATCH (c:Company) RETURN c LIMIT 5
```
Expected: 5 Company nodes with populated fields.

- [ ] **Step 5: Commit**

```bash
rm -f queue_test.db
git add scraper/main.py data/
git commit -m "feat: main orchestrator with process pool, tqdm progress, resume support"
```

---

## Task 8: Export utility — CSV dumps per region

**Files:**
- Create: `scraper/export.py`

- [ ] **Step 1: Implement scraper/export.py**

```python
# scraper/export.py
"""
Export Neo4j data to CSV files, one per region.

Usage:
  python3.11 -m scraper.export --output-dir exports/
"""
import argparse
import csv
import os
from neo4j import GraphDatabase

NEO4J_URI = "bolt://localhost:7687"
NEO4J_USER = "neo4j"
NEO4J_PASS = "patrimonial2026"

CYPHER = """
MATCH (c:Company)-[:LOCATED_IN]->(r:Region)
OPTIONAL MATCH (c)-[:IN_DEPARTEMENT]->(d:Departement)
OPTIONAL MATCH (c)-[:OPERATES_IN]->(s:Sector)
OPTIONAL MATCH (dir:Dirigeant)-[:MANAGES]->(c)
RETURN
    r.nom AS region,
    d.nom AS departement,
    c.siren AS siren,
    c.nom_entreprise AS nom_entreprise,
    c.statut AS statut,
    c.categorie AS categorie,
    c.forme_juridique AS forme_juridique,
    c.adresse_siege AS adresse_siege,
    c.code_postal AS code_postal,
    c.ville AS ville,
    c.telephone AS telephone,
    c.email AS email,
    c.site_web AS site_web,
    c.code_ape AS code_ape,
    s.nom AS secteur_activite,
    c.tranche_effectifs AS tranche_effectifs,
    c.chiffre_affaires AS chiffre_affaires,
    c.resultat_net AS resultat_net,
    c.capital_social AS capital_social,
    c.date_creation AS date_creation,
    c.tva_intracommunautaire AS tva,
    collect(dir.nom_complet) AS dirigeants,
    c.scraped_at AS scraped_at
ORDER BY r.nom, c.siren
"""

FIELDNAMES = [
    'region', 'departement', 'siren', 'nom_entreprise', 'statut', 'categorie',
    'forme_juridique', 'adresse_siege', 'code_postal', 'ville',
    'telephone', 'email', 'site_web', 'code_ape', 'secteur_activite',
    'tranche_effectifs', 'chiffre_affaires', 'resultat_net', 'capital_social',
    'date_creation', 'tva', 'dirigeants', 'scraped_at',
]


def export_by_region(output_dir: str, uri: str, user: str, password: str) -> None:
    os.makedirs(output_dir, exist_ok=True)
    driver = GraphDatabase.driver(uri, auth=(user, password))

    with driver.session() as session:
        records = session.run(CYPHER).data()

    # Group by region
    by_region = {}
    for r in records:
        region = r.get('region') or 'unknown'
        by_region.setdefault(region, []).append(r)

    for region, rows in by_region.items():
        safe_name = region.replace('/', '_').replace(' ', '_')
        path = os.path.join(output_dir, f'{safe_name}.csv')
        with open(path, 'w', newline='', encoding='utf-8-sig') as f:
            writer = csv.DictWriter(f, fieldnames=FIELDNAMES, extrasaction='ignore')
            writer.writeheader()
            for row in rows:
                row['dirigeants'] = ' | '.join(row.get('dirigeants') or [])
                writer.writerow(row)
        print(f'  Wrote {len(rows):,} rows → {path}')

    driver.close()
    print(f'\nExported {len(records):,} total records across {len(by_region)} regions.')


def main():
    parser = argparse.ArgumentParser(description='Export Neo4j to CSV by region')
    parser.add_argument('--output-dir', default='exports/')
    parser.add_argument('--neo4j-uri', default=NEO4J_URI)
    parser.add_argument('--neo4j-user', default=NEO4J_USER)
    parser.add_argument('--neo4j-pass', default=NEO4J_PASS)
    args = parser.parse_args()
    export_by_region(args.output_dir, args.neo4j_uri, args.neo4j_user, args.neo4j_pass)


if __name__ == '__main__':
    main()
```

- [ ] **Step 2: Test export with the 5 test companies already in Neo4j**

```bash
python3.11 -m scraper.export --output-dir exports/
ls exports/
```

Expected: One or more `.csv` files with company rows.

- [ ] **Step 3: Commit**

```bash
git add scraper/export.py
git commit -m "feat: CSV export per region from Neo4j"
```

---

## Task 9: README + final GitHub push

**Files:**
- Create: `README.md`

- [ ] **Step 1: Create README.md**

```markdown
# Agentic Patrimonial Bot

Scrapes full company data from pappers.fr for 212,317 French companies (SIRENE/INSEE 2026, 10–249 employees) and stores it in a Neo4j graph database.

## Setup

### Requirements
- Python 3.11
- Docker

### Install dependencies
```bash
python3.11 -m pip install -r requirements.txt
```

### Start Neo4j
```bash
docker compose -f neo4j/docker-compose.yml up -d
sleep 20
docker exec patrimonial_neo4j cypher-shell -u neo4j -p patrimonial2026 --file /dev/stdin < neo4j/schema.cypher
```

### Add data files
Copy the 18 regional Excel files into `data/`.

## Run the scraper

```bash
python3.11 -m scraper.main --data-dir data/ --queue queue.db --workers 3
```

The scraper is resumable — stop with Ctrl+C and restart anytime. Progress is saved in `queue.db`.

**Estimated runtime:** 6–10 days for all 212k companies (runs unattended).

## Export to CSV

```bash
python3.11 -m scraper.export --output-dir exports/
```

## Neo4j graph queries

Open http://localhost:7474 (login: neo4j / patrimonial2026)

```cypher
// All companies in Île-de-France
MATCH (c:Company)-[:LOCATED_IN]->(r:Region {nom: 'Île-de-France'}) RETURN c LIMIT 25

// Dirigeants managing companies in multiple regions
MATCH (d:Dirigeant)-[:MANAGES]->(c:Company)-[:LOCATED_IN]->(r:Region)
WITH d, collect(DISTINCT r.nom) AS regions WHERE size(regions) > 1
RETURN d.nom_complet, regions

// Companies with phone or email available
MATCH (c:Company) WHERE c.telephone IS NOT NULL OR c.email IS NOT NULL
RETURN c.nom_entreprise, c.telephone, c.email LIMIT 50
```

## Migrate to Neo4j Aura (cloud)

```bash
docker exec patrimonial_neo4j neo4j-admin database dump neo4j --to-path=/backups/
# Then restore via Aura console
```
```

- [ ] **Step 2: Run the full test suite**

```bash
python3.11 -m pytest tests/ -v --ignore=tests/test_writer.py
# (test_writer.py requires Neo4j — run separately if Neo4j is up)
```

Expected: all tests pass.

- [ ] **Step 3: Push everything to GitHub**

```bash
cd /Users/maxime/Desktop/agentic-patrimonial-bot
git add README.md
git commit -m "docs: add README with setup and usage instructions"
git push origin main
```

Expected: branch pushed to `https://github.com/Usyonbot/agentic-patrimonial-bot`

- [ ] **Step 4: Verify on GitHub**

Open `https://github.com/Usyonbot/agentic-patrimonial-bot` and confirm all files are visible.

---

## Running the full scrape

After all tasks are complete:

```bash
# Start Neo4j (if not already running)
docker compose -f neo4j/docker-compose.yml up -d

# Start the full scrape (runs for ~6–10 days unattended)
python3.11 -m scraper.main --data-dir data/ --queue queue.db --workers 3

# Monitor progress anytime
python3.11 -c "from scraper.loader import queue_stats; print(queue_stats('queue.db'))"
```
