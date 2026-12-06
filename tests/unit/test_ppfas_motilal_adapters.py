from pathlib import Path

import pytest

from fundtruth.ingestion.adapters.motilal import parse_motilal_portfolio
from fundtruth.ingestion.adapters.ppfas import parse_ppfas_portfolio

PPFAS_DIR = Path("data/raw/amc_portfolios/ppfas")
MOTILAL_DIR = Path("data/raw/amc_portfolios/motilal_oswal")


def test_parse_ppfas_files() -> None:
    files = sorted(PPFAS_DIR.glob("*"))
    if not files:
        pytest.skip("PPFAS raw files not present")

    for fp in files:
        df, meta = parse_ppfas_portfolio(fp)
        assert not df.empty, f"No rows parsed in {fp.name}"
        assert 50.0 <= meta["equity_weight_pct"] <= 102.0, f"Unexpected sum in {fp.name}: {meta}"


def test_parse_motilal_files() -> None:
    files = sorted(MOTILAL_DIR.glob("*.xlsx"))
    if not files:
        pytest.skip("Motilal Oswal raw files not present")

    for fp in files:
        df, meta = parse_motilal_portfolio(fp)
        assert not df.empty, f"No rows parsed in {fp.name}"
        assert 70.0 <= meta["equity_weight_pct"] <= 102.0, f"Unexpected sum in {fp.name}: {meta}"