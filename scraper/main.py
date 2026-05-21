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

    excel_files = glob.glob(f'{args.data_dir}/*.xlsx')
    if not excel_files:
        print(f'No .xlsx files found in {args.data_dir}/')
        sys.exit(1)

    print(f'Loading {len(excel_files)} Excel files into queue...')
    load_excel_files(excel_files, args.queue)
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
