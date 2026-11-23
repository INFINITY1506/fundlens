"""Nippon India Mutual Fund. One workbook with ~110 sheets (one per scheme) per month.

Link format: /InvestorServices/FactsheetsDocuments/NIMF-MONTHLY-PORTFOLIO-31-Oct-26.xls
(served as .xls but is actually xlsx). The 'Index' sheet maps codes to names; we read each
scheme's own title cell instead, so the Index sheet is just skipped (it has no holdings table).
"""

import re
from datetime import date
from pathlib import Path

from fundlens.holdings.sources import AmcSource, download_file, fetch_text, find_links

BASE_URL = "https://mf.nipponindiaim.com"
PAGE_URL = f"{BASE_URL}/investor-service/downloads/factsheet-portfolio-and-other-disclosures"


def link_pattern(month_end: date) -> re.Pattern[str]:
    return re.compile(
        rf"NIMF-MONTHLY-PORTFOLIO-{month_end.day}-{month_end:%b}-{month_end:%y}\.xlsx?$", re.I
    )


def download(folder: Path, month_end: date) -> list[Path]:
    links = find_links(fetch_text(PAGE_URL), link_pattern(month_end))
    paths = []
    for link in links[:1]:
        url = link if link.startswith("http") else BASE_URL + link
        paths.append(download_file(url, folder / link.rsplit("/", 1)[-1]))
    return paths


SOURCE = AmcSource(slug="nippon", amc="Nippon India Mutual Fund", download=download)
