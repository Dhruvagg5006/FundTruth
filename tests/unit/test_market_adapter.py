from pathlib import Path

import pytest

from fundtruth.ingestion.adapters.market import (
    parse_bse_bhavcopy_file,
    parse_bse_index_history_json,
    parse_nse_bhavcopy_file,
)


def test_market_parsers() -> None:
    nse_files = sorted(Path("data/raw/nse_bhavcopy").glob("sec_bhavdata_full_*.csv"))
    bse_files = sorted(Path("data/raw/bse_bhavcopy").glob("*.CSV"))
    bse_idx = Path("data/raw/benchmarks/bse_250_smallcap_history_20231201_20261204.json")
    if not (nse_files and bse_files and bse_idx.exists()):
        pytest.skip("Market raw files not present")

    nse_df = parse_nse_bhavcopy_file(nse_files[0], {"HDFCBANK": "INE040A01034"})
    assert len(nse_df) == 1
    assert nse_df.iloc[0]["exchange"] == "NSE"

    bse_df = parse_bse_bhavcopy_file(bse_files[0], {"INE040A01034"})
    assert len(bse_df) == 1
    assert bse_df.iloc[0]["exchange"] == "BSE"

    idx_df = parse_bse_index_history_json(bse_idx, "BSE 250 SmallCap Index")
    assert len(idx_df) >= 700