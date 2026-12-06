import pandas as pd

from fundtruth.quality.holdings_checks import validate_and_split_holdings


def test_quality_gate_quarantines_bad_weight_sum() -> None:
    df = pd.DataFrame(
        [
            {
                "amc": "HDFC",
                "scheme_name": "Good Fund",
                "as_of_date": "2026-10-31",
                "isin": "INE040A01034",
                "asset_class": "INDIAN_EQUITY",
                "quantity": 100.0,
                "market_value_lacs": 500.0,
                "weight_pct": 95.0,
                "source_file": "good.xlsx",
            },
            {
                "amc": "HDFC",
                "scheme_name": "Bad Sum Fund",
                "as_of_date": "2026-10-31",
                "isin": "INE040A01034",
                "asset_class": "INDIAN_EQUITY",
                "quantity": 10.0,
                "market_value_lacs": 50.0,
                "weight_pct": 12.0,
                "source_file": "bad.xlsx",
            },
        ]
    )

    clean_df, quarantine_df = validate_and_split_holdings(df)
    assert len(clean_df) == 1
    assert clean_df.iloc[0]["scheme_name"] == "Good Fund"
    assert len(quarantine_df) == 1
    assert "weight_sum_out_of_bounds" in quarantine_df.iloc[0]["quarantine_reason"]