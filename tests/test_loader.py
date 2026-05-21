# tests/test_loader.py
import sqlite3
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
