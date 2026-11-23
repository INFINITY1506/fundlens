"""PPFAS Mutual Fund (Parag Parikh). One .xlsx per scheme per month, linked from a static page.

Link format (under /downloads/portfolio-disclosure/2026/):
    PPFCF_PPFAS_Monthly_Portfolio_Report_October_31_2026.xlsx
The prefix (PPFCF, PPLCF, PPTSF, …) is the scheme code. We skip the combined
"PPFAS_Monthly_Portfolio_Report_*.xls" file because it duplicates the per-scheme files.
"""

import re
from datetime import date
from pathlib import Path

from fundlens.holdings.sources import AmcSource, download_file, fetch_text, find_links

BASE_URL = "https://amc.ppfas.com"
PAGE_URL = f"{BASE_URL}/downloads/portfolio-disclosure/"


def link_pattern(month_end: date) -> re.Pattern[str]:
    return re.compile(
        rf"/{month_end.year}/[A-Z]+_PPFAS_Monthly_Portfolio_Report_{month_end:%B}_"
        rf"{month_end.day}_{month_end.year}\.xlsx",
        re.I,
    )


def download(folder: Path, month_end: date) -> list[Path]:
    links = find_links(fetch_text(PAGE_URL), link_pattern(month_end))
    paths = []
    for link in links:
        filename = link.split("?")[0].rsplit("/", 1)[-1]
        url = link if link.startswith("http") else BASE_URL + link
        paths.append(download_file(url, folder / filename))
    return paths


SOURCE = AmcSource(slug="ppfas", amc="PPFAS Mutual Fund", download=download)
