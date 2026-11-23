import zipfile
from datetime import date

import pytest

from fundlens.holdings.adapters import REGISTRY, dsp, nippon, ppfas
from fundlens.holdings.sources import (
    excel_files,
    extract_excel_members,
    find_links,
    month_end_for,
    previous_month_end,
)

OCT = date(2026, 10, 31)


def test_ppfas_link_pattern_selects_only_target_month_per_scheme_xlsx():
    html = """
      <a href="/downloads/portfolio-disclosure/2026/PPFCF_PPFAS_Monthly_Portfolio_Report_October_31_2026.xlsx?09112026">x</a>
      <a href="/downloads/portfolio-disclosure/2026/PPTSF_PPFAS_Monthly_Portfolio_Report_October_31_2026.xlsx?1">x</a>
      <a href="/downloads/portfolio-disclosure/2026/PPFCF_PPFAS_Monthly_Portfolio_Report_September_30_2026.xlsx">x</a>
      <a href="/downloads/portfolio-disclosure/2026/PPFAS_Monthly_Portfolio_Report_October_31_2026.xls">x</a>
    """
    links = find_links(html, ppfas.link_pattern(OCT))
    assert [link.split("/")[-1].split("_")[0] for link in links] == ["PPFCF", "PPTSF"]


def test_nippon_link_pattern_skips_fortnightly():
    html = """
      <a href="/InvestorServices/FactsheetsDocuments/NIMF-FORTNIGHTLY-PORTFOLIO-31-Oct-26.xls">f</a>
      <a href="/InvestorServices/FactsheetsDocuments/NIMF-MONTHLY-PORTFOLIO-31-Oct-26.xls">m</a>
      <a href="/InvestorServices/FactsheetsDocuments/NIMF-MONTHLY-PORTFOLIO-30-Sep-26.xls">m</a>
    """
    assert find_links(html, nippon.link_pattern(OCT)) == [
        "/InvestorServices/FactsheetsDocuments/NIMF-MONTHLY-PORTFOLIO-31-Oct-26.xls"
    ]


@pytest.mark.parametrize(
    ("month_end", "expected"),
    [
        (OCT, "dsp-monthend-portfolio-as-on-31-october-2026.zip"),
        (date(2026, 8, 31), "dsp-monthend-portfolio-as-on-31-aug-2026.zip"),
        (date(2026, 3, 31), "monthend-portfolio-31march2026.zip"),
        (date(2026, 6, 30), "monthend-portfolios_30_june_2026.zip"),
    ],
)
def test_dsp_select_links_handles_inconsistent_names(month_end, expected):
    links = [
        "https://x/a/dsp-monthend-portfolio-as-on-31-october-2026.zip",
        "https://x/b/dsp-monthend-portfolio-as-on-31-aug-2026.zip",
        "https://x/c/monthend-portfolio-31march2026.zip",
        "https://x/d/monthend-portfolios_30_june_2026.zip",
        "https://x/e/monthend-portfolio-january-31-2026.zip",
    ]
    assert [link.rsplit("/", 1)[-1] for link in dsp.select_links(links, month_end)] == [expected]


def test_extract_excel_members_flattens_paths_and_ignores_other_files(tmp_path):
    zip_path = tmp_path / "bundle.zip"
    with zipfile.ZipFile(zip_path, "w") as archive:
        archive.writestr("../../evil.xlsx", b"not really excel")
        archive.writestr("nested/dir/Equity.xlsx", b"x")
        archive.writestr("readme.txt", b"hello")
        archive.writestr("__MACOSX/._Equity.xlsx", b"x")
    extracted = extract_excel_members(zip_path)
    assert sorted(p.name for p in extracted) == ["Equity.xlsx", "evil.xlsx"]
    assert all(p.parent == tmp_path for p in extracted)  # nothing escapes the folder
    assert not (tmp_path / "readme.txt").exists()
    assert [p.name for p in excel_files(tmp_path)] == ["Equity.xlsx", "evil.xlsx"]


def test_excel_files_missing_folder_is_empty(tmp_path):
    assert excel_files(tmp_path / "nope") == []


def test_month_helpers():
    assert month_end_for("2026-02") == date(2026, 2, 28)
    assert previous_month_end(date(2026, 11, 23)) == OCT
    assert previous_month_end(date(2027, 1, 5)) == date(2026, 12, 31)


def test_registry_slugs_unique_and_manual_sources_have_instructions():
    assert {"ppfas", "nippon", "dsp", "hdfc", "sbi", "icici", "kotak"} <= set(REGISTRY)
    for source in REGISTRY.values():
        assert source.download is not None or source.manual_instructions
