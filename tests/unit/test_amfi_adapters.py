from pathlib import Path

import pytest

from fundtruth.ingestion.adapters.amfi import (
    parse_amfi_mcap_excel,
    parse_amfi_ter_excel,
    parse_mfapi_nav_json,
)


def test_parse_amfi_samples() -> None:
    nav_files = sorted(Path("data/raw/amfi_nav_history").glob("*.json"))
    mcap_files = sorted(Path("data/raw/amfi_mcap").glob("*.xlsx"))
    ter_files = sorted(Path("data/raw/amfi_ter").glob("*.xlsx"))
    if not (nav_files and mcap_files and ter_files):
        pytest.skip("AMFI raw files not present")

    nav_df = parse_mfapi_nav_json(nav_files[0])
    assert not nav_df.empty
    assert (nav_df["nav"] > 0).all()

    mcap_df = parse_amfi_mcap_excel(mcap_files[-1])
    assert set(mcap_df["sebi_tier"]).issuperset({"Large Cap", "Mid Cap", "Small Cap"})

    ter_df = parse_amfi_ter_excel(ter_files[-1])
    assert not ter_df.empty
    assert (ter_df["direct_ter_pct"] >= 0).all()