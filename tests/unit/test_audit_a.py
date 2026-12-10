import pandas as pd

from fundtruth.audits.audit_a_riskometer import compute_audit_a, map_risk_value_to_label


def test_sebi_table_11_mapping() -> None:
    assert map_risk_value_to_label(1.0) == "Low"
    assert map_risk_value_to_label(3.5) == "Moderately High"
    assert map_risk_value_to_label(4.8) == "High"
    assert map_risk_value_to_label(6.3) == "Very High"


def test_audit_a_synthetic_portfolio() -> None:
    holdings = pd.DataFrame(
        [
            {"scheme_id": 1, "as_of_date": "2026-10-31", "isin": "INE001A01011", "asset_class": "INDIAN_EQUITY", "weight_pct": 50.0},
            {"scheme_id": 1, "as_of_date": "2026-10-31", "isin": "INE002A01018", "asset_class": "INDIAN_EQUITY", "weight_pct": 40.0},
        ]
    )
    meta = pd.DataFrame(
        [{"scheme_id": 1, "as_of_date": "2026-10-31", "cash_pct": 10.0, "scheme_riskometer": "Very High"}]
    )
    mcap = pd.DataFrame(
        [
            {"period_end_date": "2026-06-30", "isin": "INE001A01011", "sebi_tier": "Large Cap"},
            {"period_end_date": "2026-06-30", "isin": "INE002A01018", "sebi_tier": "Small Cap"},
        ]
    )
    dates = pd.bdate_range("2025-10-01", "2026-10-31")
    prices = pd.concat(
        [
            pd.DataFrame({"isin": "INE001A01011", "trade_date": dates, "exchange": "BSE", "close_price": 100.0, "turnover_inr": 6e8}),
            pd.DataFrame({"isin": "INE002A01018", "trade_date": dates, "exchange": "BSE", "close_price": 100.0, "turnover_inr": 1e7}),
        ],
        ignore_index=True,
    )

    out = compute_audit_a(holdings, meta, mcap, prices)
    assert len(out) == 1
    assert out.iloc[0]["implied_label"] == "Very High"
    assert bool(out.iloc[0]["is_match"]) is True