"""AMC source definitions plus shared download / file-discovery helpers.

Raw files live in data/raw/holdings/<slug>/<YYYY-MM>/ (gitignored). Adapters with a `download`
function fetch into that folder; for the rest, a human drops the AMC's month-end portfolio files
there (see data/raw/holdings/README.md). Every .xlsx/.xls in the folder (and inside any .zip) is
parsed sheet-by-sheet with fundlens.holdings.sebi.
"""

import calendar
import re
import zipfile
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

import httpx
import pandas as pd

from fundlens.config import RAW_DIR

HOLDINGS_RAW_DIR = RAW_DIR / "holdings"
EXCEL_SUFFIXES = (".xlsx", ".xls", ".xlsm")
MAX_ZIP_MEMBER_BYTES = 50_000_000  # guard against zip bombs
BROWSER_UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_0) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/130 Safari/537.36"
)

Downloader = Callable[[Path, date], list[Path]]


@dataclass(frozen=True)
class AmcSource:
    slug: str  # folder under data/raw/holdings/
    amc: str  # exact AMFI AMC name in the scheme master
    download: Downloader | None = None  # None -> files must be dropped in manually
    aliases: dict[str, str] = field(default_factory=dict)  # AMC title key -> AMFI name key
    manual_instructions: str = ""  # what to download, for AMCs without a downloader


def month_folder(slug: str, month_end: date, root: Path = HOLDINGS_RAW_DIR) -> Path:
    return root / slug / f"{month_end:%Y-%m}"


def month_end_for(month: str) -> date:
    """'2026-10' -> date(2026, 10, 31)."""
    year, mon = (int(part) for part in month.split("-"))
    return date(year, mon, calendar.monthrange(year, mon)[1])


def previous_month_end(today: date) -> date:
    first = today.replace(day=1)
    year, mon = (first.year - 1, 12) if first.month == 1 else (first.year, first.month - 1)
    return date(year, mon, calendar.monthrange(year, mon)[1])


def fetch_text(url: str, timeout_s: float = 60.0) -> str:
    response = httpx.get(
        url, timeout=timeout_s, headers={"User-Agent": BROWSER_UA}, follow_redirects=True
    )
    response.raise_for_status()
    return response.text


def download_file(url: str, dest: Path, timeout_s: float = 180.0) -> Path:
    response = httpx.get(
        url, timeout=timeout_s, headers={"User-Agent": BROWSER_UA}, follow_redirects=True
    )
    response.raise_for_status()
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(response.content)
    return dest


def find_links(html: str, pattern: re.Pattern[str]) -> list[str]:
    """Unique href/src-like strings in `html` that match `pattern`, in page order."""
    seen: dict[str, None] = {}
    for match in re.finditer(r"""["'(]([^"'()<>\s]+)["')]""", html):
        link = match.group(1)
        if pattern.search(link):
            seen.setdefault(link, None)
    return list(seen)


def extract_excel_members(zip_path: Path) -> list[Path]:
    """Extract only Excel members of `zip_path` into its folder, flattening any paths."""
    extracted: list[Path] = []
    with zipfile.ZipFile(zip_path) as archive:
        for info in archive.infolist():
            name = Path(info.filename).name
            if info.is_dir() or not name.lower().endswith(EXCEL_SUFFIXES) or name.startswith("."):
                continue
            if info.file_size > MAX_ZIP_MEMBER_BYTES:
                raise ValueError(f"{zip_path.name}: member {name} too large ({info.file_size} B)")
            dest = zip_path.parent / name
            dest.write_bytes(archive.read(info))
            extracted.append(dest)
    return extracted


def excel_files(folder: Path) -> list[Path]:
    """All Excel files in `folder`, extracting any zips first. Sorted for determinism."""
    if not folder.exists():
        return []
    for zip_path in sorted(folder.glob("*.zip")):
        extract_excel_members(zip_path)
    return sorted(
        p
        for p in folder.iterdir()
        if p.suffix.lower() in EXCEL_SUFFIXES and not p.name.startswith(("~$", "."))
    )


def iter_sheets(path: Path) -> Iterator[tuple[str, pd.DataFrame]]:
    """Yield (sheet_name, frame read with header=None) for every sheet in an Excel file."""
    with pd.ExcelFile(path) as book:
        for sheet_name in book.sheet_names:
            yield str(sheet_name), pd.read_excel(book, sheet_name=sheet_name, header=None)
