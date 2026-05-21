# tests/test_writer.py
# Note: requires Neo4j running (docker compose -f neo4j/docker-compose.yml up -d)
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
