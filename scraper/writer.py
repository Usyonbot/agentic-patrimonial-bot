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

        if meta.get('region'):
            tx.run("""
                MERGE (r:Region {nom: $region})
                WITH r
                MATCH (c:Company {siren: $siren})
                MERGE (c)-[:LOCATED_IN]->(r)
            """, region=meta['region'], siren=data['siren'])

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

        if data.get('code_ape') and data.get('secteur_activite'):
            tx.run("""
                MERGE (s:Sector {code_ape: $code_ape})
                SET s.nom = $secteur_activite
                WITH s
                MATCH (c:Company {siren: $siren})
                MERGE (c)-[:OPERATES_IN]->(s)
            """, code_ape=data['code_ape'], secteur_activite=data['secteur_activite'], siren=data['siren'])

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
