from __future__ import annotations

import pandas as pd
import pandera.pandas as pa
from pandera.errors import SchemaError, SchemaErrors

HOLDINGS_SCHEMA = pa.DataFrameSchema(
    columns={
        "amc": pa.Column(str, checks=pa.Check.isin(["HDFC", "Nippon", "PPFAS", "Motilal Oswal"])),
        "scheme_name": pa.Column(str, checks=pa.Check.str_length(min_value=3)),
        "as_of_date": pa.Column(str, checks=pa.Check.str_matches(r"^\d{4}-\d{2}-\d{2}$")),
        "isin": pa.Column(str, checks=pa.Check.str_matches(r"^[A-Z]{2}[A-Z0-9]{9}\d$")),
        "asset_class": pa.Column(
            str,
            checks=pa.Check.isin(["INDIAN_EQUITY", "FOREIGN_EQUITY", "REIT_INVIT", "MF_OR_ETF"]),
        ),
        "quantity": pa.Column(float, checks=pa.Check.ge(0.0), coerce=True),
        "market_value_lacs": pa.Column(float, checks=pa.Check.ge(0.0), coerce=True),
        "weight_pct": pa.Column(float, checks=[pa.Check.ge(0.0), pa.Check.le(100.0)], coerce=True),
        "source_file": pa.Column(str, checks=pa.Check.str_length(min_value=1)),
    },
    strict=False,
)


def validate_and_split_holdings(
    df: pd.DataFrame,
    min_weight_sum: float = 50.0,
    max_weight_sum: float = 102.0,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Validate holdings with Pandera and group weight sums; return (clean_df, quarantine_df)."""
    if df.empty:
        return df.copy(), df.copy()

    quarantine_parts: list[pd.DataFrame] = []
    clean_parts: list[pd.DataFrame] = []

    for (amc, scheme_name, as_of_date), group in df.groupby(
        ["amc", "scheme_name", "as_of_date"], sort=True
    ):
        g = group.copy()
        total_wt = float(g["weight_pct"].sum())
        if not (min_weight_sum <= total_wt <= max_weight_sum):
            g["quarantine_reason"] = f"weight_sum_out_of_bounds:{total_wt:.2f}"
            quarantine_parts.append(g)
            continue

        try:
            validated = HOLDINGS_SCHEMA.validate(g, lazy=True)
            clean_parts.append(validated)
        except (SchemaError, SchemaErrors) as exc:
            g["quarantine_reason"] = f"pandera_error:{str(exc)[:180]}"
            quarantine_parts.append(g)

    clean_df = pd.concat(clean_parts, ignore_index=True) if clean_parts else df.iloc[0:0].copy()
    quarantine_df = (
        pd.concat(quarantine_parts, ignore_index=True)
        if quarantine_parts
        else pd.DataFrame(columns=[*df.columns, "quarantine_reason"])
    )
    return clean_df, quarantine_df