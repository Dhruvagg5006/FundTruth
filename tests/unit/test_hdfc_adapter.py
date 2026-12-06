from pathlib import Path

import pytest

from fundtruth.ingestion.adapters.hdfc import parse_hdfc_portfolio

HDFC_DIR = Path("data/raw/amc_portfolios/hdfc")


def test_parse_all_hdfc_files() -> None:
    files = sorted(HDFC_DIR.glob("*.xlsx"))
    if not files:
        pytest.skip("Raw HDFC files not present")

    for fp in files:
        df, meta = parse_hdfc_portfolio(fp)
        assert not df.empty, f"No holdings parsed in {fp.name}"
        assert df["isin"].str.match(r"^IN[EF][A-Z0-9]{9}$").all()
        total_pct = meta["equity_weight_pct"] + meta["cash_pct"]
        assert 95.0 <= total_pct <= 102.0, f"Unexpected total in {fp.name}: {meta}"
        assert meta["scheme_riskometer"] == "Very High", f"Unexpected riskometer in {fp.name}: {meta}"