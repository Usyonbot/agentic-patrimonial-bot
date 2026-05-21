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
