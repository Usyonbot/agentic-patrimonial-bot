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
                time.sleep(random.uniform(1.0, 3.0))
                return page

            time.sleep(backoff)

        except Exception as e:
            if attempt < max_retries - 1:
                wait = backoff * (2 ** attempt)
                print(f'  ⚠ {siren} fetch error ({e}), retry in {wait:.1f}s')
                time.sleep(wait)
            else:
                raise

    raise RuntimeError(f'Failed to fetch {siren} after {max_retries} attempts')
