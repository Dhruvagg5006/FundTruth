from pathlib import Path

import pytest

from fundtruth.ingestion.adapters.nippon import parse_nippon_workbook

NIPPON_SAMPLE = Path("data/raw/amc_portfolios/nippon/NIMF-MONTHLY-PORTFOLIO-31-Oct-26.xls")


def test_parse_nippon_oct_2026() -> None:
    if not NIPPON_SAMPLE.exists():
        pytest.skip("Nippon sample workbook not present")

    df, metas = parse_nippon_workbook(NIPPON_SAMPLE)
    assert not df.empty
    assert len(metas) >= 10
    for m in metas:
        assert m["holdings_count"] >= 20, f"Too few holdings in {m}"
        assert 75.0 <= m["equity_weight_pct"] <= 102.0, f"Unexpected sum in {m}"