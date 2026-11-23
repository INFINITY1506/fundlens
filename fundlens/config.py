"""Filesystem locations. Override the data root with the FUNDLENS_DATA_DIR env var."""

import os
from pathlib import Path

REPO_ROOT: Path = Path(__file__).resolve().parents[1]
DATA_DIR: Path = Path(os.environ.get("FUNDLENS_DATA_DIR", REPO_ROOT / "data"))
RAW_DIR: Path = DATA_DIR / "raw"
PROCESSED_DIR: Path = DATA_DIR / "processed"

SCHEME_MASTER_PATH: Path = PROCESSED_DIR / "scheme_master.parquet"
TER_PATH: Path = PROCESSED_DIR / "ter.parquet"
HOLDINGS_PATH: Path = PROCESSED_DIR / "holdings.parquet"
HOLDINGS_REPORT_PATH: Path = PROCESSED_DIR / "holdings_report.csv"

HTTP_USER_AGENT: str = "FundLens/0.1 (open-source mutual fund analyzer; data ingest)"
