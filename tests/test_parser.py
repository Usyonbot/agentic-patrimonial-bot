# tests/test_parser.py
from scrapling.parser import Adaptor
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
    assert result['chiffre_affaires'] == 1020000.0

def test_parse_null_for_locked_contact():
    page = get_fixture_page()
    result = parse_company_page(page, '300474574')
    assert result['telephone'] is None
    assert result['email'] is None
