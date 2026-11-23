"""DSP Mutual Fund. One .zip per month with an equity workbook (one sheet per scheme) + a debt one.

Zip names are inconsistent month to month, e.g.
  dsp-monthend-portfolio-as-on-31-october-2026.zip, monthend-portfolios_30_june_2026.zip,
  monthend-portfolio-31march2026.zip, dsp-monthend-portfolio-as-on-31-aug-2026.zip
so we match any 'monthend-portfolio' zip containing the month name (full or 3-letter) and year.
"""

import re
from datetime import date
from pathlib import Path

from fundlens.holdings.sources import AmcSource, download_file, fetch_text, find_links

PAGE_URL = "https://www.dspim.com/mandatory-disclosures/portfolio-disclosures"
_MONTHEND_ZIP = re.compile(r"monthend-portfolio[^\"'\s]*\.zip$", re.I)


def select_links(links: list[str], month_end: date) -> list[str]:
    full, short, year = (
        month_end.strftime("%B").lower(),
        month_end.strftime("%b").lower(),
        str(month_end.year),
    )
    chosen = []
    for link in links:
        filename = link.rsplit("/", 1)[-1].lower()
        if year in filename and (
            full in filename or re.search(rf"(?<![a-z]){short}(?![a-z])", filename)
        ):
            chosen.append(link)
    return chosen


def download(folder: Path, month_end: date) -> list[Path]:
    links = select_links(find_links(fetch_text(PAGE_URL), _MONTHEND_ZIP), month_end)
    return [download_file(link, folder / link.rsplit("/", 1)[-1]) for link in links[:1]]


SOURCE = AmcSource(
    slug="dsp",
    amc="DSP Mutual Fund",
    download=download,
    aliases={
        "dsp nifty midcap 150 qlty 50 index fund": "dsp nifty midcap 150 quality 50 index fund",
    },
)
