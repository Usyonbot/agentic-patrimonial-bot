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
