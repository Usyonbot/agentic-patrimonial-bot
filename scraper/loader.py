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
    try:
        for path in paths:
            wb = openpyxl.load_workbook(path, read_only=True)
            ws = wb.active
            header_row = None
            for row in ws.iter_rows(values_only=True):
                if header_row is None:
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
                except Exception as e:
                    print(f'  Warning: skipping row {siren}: {e}')
            wb.close()
        conn.commit()
    finally:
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
