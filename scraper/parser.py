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
    """Parse all <table tr> into {label: value} dict.
    Joins multiple value cells with a space (handles rows like Adresse complète
    where street and postal code are in separate cells).
    """
    result = {}
    for row in page.css('table tr'):
        cells = [t.strip() for t in row.css('::text').getall() if t.strip()]
        if len(cells) >= 2:
            key = cells[0].rstrip(':').strip()
            result[key] = ' '.join(cells[1:])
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

    statut = None
    for el in page.css('[class*="siren"]'):
        texts = [t.strip() for t in el.css('::text').getall() if t.strip()]
        for t in texts:
            if t in ('Active', 'Fermée', 'En liquidation', 'En procédure collective'):
                statut = t
                break

    adresse = tbl.get('Adresse', '')
    adresse_complete = tbl.get('Adresse complète', adresse)
    code_postal = None
    ville = None
    cp_match = re.search(r'\b(\d{5})\s+(.+)$', adresse_complete)
    if cp_match:
        code_postal = cp_match.group(1)
        ville = cp_match.group(2).strip()

    tel_raw = tbl.get('Téléphone', '')
    email_raw = tbl.get('Email', '')
    site_raw = tbl.get('Site internet', '')
    telephone = None if _locked(tel_raw) else tel_raw or None
    email = None if _locked(email_raw) else email_raw or None
    site_web = None if _locked(site_raw) or site_raw == 'Non disponible' else site_raw or None

    chiffre_affaires = _parse_french_number(tbl.get("Chiffre d'affaires (€)", ''))
    resultat_net = _parse_french_number(tbl.get('Résultat net (€)', ''))
    marge_brute = _parse_french_number(tbl.get('Marge brute (€)', ''))
    ebitda = _parse_french_number(tbl.get('EBITDA - EBE (€)', ''))
    capital_social = _parse_french_number(tbl.get('Capital social', ''))

    effectif_raw = tbl.get('Effectif', tbl.get('Effectifs', ''))
    effectifs = None
    try:
        effectifs = int(effectif_raw.replace(' ', ''))
    except (ValueError, AttributeError):
        pass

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
