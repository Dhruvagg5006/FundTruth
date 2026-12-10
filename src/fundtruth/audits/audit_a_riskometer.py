from __future__ import annotations

import numpy as np
import pandas as pd

MCAP_SCORE_MAP: dict[str, float] = {
    "Large Cap": 5.0,
    "Mid Cap": 7.0,
    "Small Cap": 9.0,
}


def map_risk_value_to_label(score: float) -> str:
    """Map SEBI Annexure A Table 11 portfolio risk score to Risk-o-meter label."""
    if score <= 1.0:
        return "Low"
    if score <= 2.0:
        return "Low to Moderate"
    if score <= 3.0:
        return "Moderate"
    if score <= 4.0:
        return "Moderately High"
    if score <= 5.0:
        return "High"
    return "Very High"


def _compute_stock_metrics_for_date(
    prices_df: pd.DataFrame,
    as_of_dt: pd.Timestamp,
) -> pd.DataFrame:
    """Compute 2-year daily volatility (max across exchanges) and 3-month avg daily turnover."""
    start_2y = as_of_dt - pd.Timedelta(days=730)
    start_3m = as_of_dt - pd.Timedelta(days=90)

    win_2y = prices_df[
        (prices_df["trade_date"] > start_2y) & (prices_df["trade_date"] <= as_of_dt)
    ].sort_values(["isin", "exchange", "trade_date"])

    if win_2y.empty:
        return pd.DataFrame(columns=["isin", "vol_score", "liq_score"])

    win_2y = win_2y.copy()
    win_2y["ret"] = win_2y.groupby(["isin", "exchange"])["close_price"].pct_change()
    vol_by_ex = (
        win_2y.dropna(subset=["ret"])
        .groupby(["isin", "exchange"], as_index=False)["ret"]
        .agg(daily_vol="std", n_obs="count")
    )

    # SEBI rule: < 3 months (~60 trading days) assigned 6; otherwise max vol across exchanges
    vol_by_ex["ex_vol_score"] = np.where(
        (vol_by_ex["n_obs"] < 60) | (vol_by_ex["daily_vol"] > 0.01),
        6.0,
        5.0,
    )
    vol_isin = vol_by_ex.groupby("isin", as_index=False)["ex_vol_score"].max().rename(
        columns={"ex_vol_score": "vol_score"}
    )

    # 3-month liquidity proxy from NSE/BSE daily turnover (INR)
    win_3m = win_2y[(win_2y["trade_date"] > start_3m) & (win_2y["exchange"].isin(["NSE", "BSE"]))]
    if win_3m.empty:
        win_3m = win_2y[win_2y["trade_date"] > start_3m]

    liq_isin = (
        win_3m.groupby("isin", as_index=False)["turnover_inr"]
        .mean()
        .rename(columns={"turnover_inr": "avg_turnover_inr"})
    )
    # >= 50 Cr -> 5, 5..50 Cr -> 7, < 5 Cr -> 9
    liq_isin["liq_score"] = np.where(
        liq_isin["avg_turnover_inr"] >= 5e8,
        5.0,
        np.where(liq_isin["avg_turnover_inr"] >= 5e7, 7.0, 9.0),
    )

    return vol_isin.merge(liq_isin[["isin", "liq_score"]], on="isin", how="outer")


def compute_audit_a(
    holdings_df: pd.DataFrame,
    meta_df: pd.DataFrame,
    mcap_df: pd.DataFrame,
    prices_df: pd.DataFrame,
) -> pd.DataFrame:
    """Reconstruct monthly SEBI Risk-o-meter score and label for all active schemes."""
    if holdings_df.empty:
        return pd.DataFrame()

    hdf = holdings_df.copy()
    hdf["as_of_date"] = pd.to_datetime(hdf["as_of_date"])

    mdf = mcap_df.copy()
    mdf["period_end_date"] = pd.to_datetime(mdf["period_end_date"])
    mdf = mdf.sort_values("period_end_date")

    pdf = prices_df.copy()
    pdf["trade_date"] = pd.to_datetime(pdf["trade_date"])

    meta_lookup = meta_df.copy()
    meta_lookup["as_of_date"] = pd.to_datetime(meta_lookup["as_of_date"])

    results: list[dict] = []
    for as_of_dt, date_group in hdf.groupby("as_of_date", sort=True):
        # Latest AMFI Market Cap list on or before as_of_dt (fallback to earliest if 2024-01..05)
        elig_periods = mdf[mdf["period_end_date"] <= as_of_dt]["period_end_date"]
        chosen_period = elig_periods.max() if not elig_periods.empty else mdf["period_end_date"].min()
        tier_map = (
            mdf[mdf["period_end_date"] == chosen_period]
            .set_index("isin")["sebi_tier"]
            .to_dict()
        )

        stock_metrics = _compute_stock_metrics_for_date(pdf, as_of_dt).set_index("isin")

        for scheme_id, s_group in date_group.groupby("scheme_id"):
            meta_row = meta_lookup[
                (meta_lookup["scheme_id"] == scheme_id) & (meta_lookup["as_of_date"] == as_of_dt)
            ]
            cash_pct = float(meta_row["cash_pct"].iloc[0]) if not meta_row.empty else 0.0
            disclosed_label = (
                meta_row["scheme_riskometer"].iloc[0] if not meta_row.empty else None
            )

            eq_rows = s_group[s_group["asset_class"] == "INDIAN_EQUITY"]
            mcap_weighted = 0.0
            vol_weighted = 0.0
            liq_weighted = 0.0
            eq_weight_sum = 0.0
            mcap_known_weight = 0.0

            for _, row in eq_rows.iterrows():
                w = float(row["weight_pct"]) / 100.0
                isin = row["isin"]
                eq_weight_sum += w

                tier = tier_map.get(isin)
                if tier in MCAP_SCORE_MAP:
                    mcap_known_weight += w
                m_val = MCAP_SCORE_MAP.get(tier, 9.0)

                if isin in stock_metrics.index:
                    v_val = float(stock_metrics.loc[isin, "vol_score"])
                    l_val = float(stock_metrics.loc[isin, "liq_score"])
                    if pd.isna(v_val):
                        v_val = 6.0
                    if pd.isna(l_val):
                        l_val = 9.0
                else:
                    v_val, l_val = 6.0, 9.0

                mcap_weighted += w * m_val
                vol_weighted += w * v_val
                liq_weighted += w * l_val

            eq_score = (mcap_weighted + vol_weighted + liq_weighted) / 3.0
            eq_opt = (mcap_weighted + vol_weighted + (eq_weight_sum * 5.0)) / 3.0
            eq_cons = (mcap_weighted + vol_weighted + (eq_weight_sum * 9.0)) / 3.0

            # Non-equity holdings
            non_eq_score = (cash_pct / 100.0) * 1.0
            for _, row in s_group[s_group["asset_class"] != "INDIAN_EQUITY"].iterrows():
                w = float(row["weight_pct"]) / 100.0
                ac = row["asset_class"]
                r_val = 7.0 if ac in {"REIT_INVIT", "FOREIGN_EQUITY"} else 6.0
                non_eq_score += w * r_val

            total_score = round(eq_score + non_eq_score, 4)
            implied_label = map_risk_value_to_label(total_score)

            results.append(
                {
                    "scheme_id": int(scheme_id),
                    "as_of_date": as_of_dt.date(),
                    "mcap_component": round(mcap_weighted, 4),
                    "vol_component": round(vol_weighted, 4),
                    "liq_proxy_component": round(liq_weighted, 4),
                    "reconstructed_score": total_score,
                    "score_optimistic": round(eq_opt + non_eq_score, 4),
                    "score_conservative": round(eq_cons + non_eq_score, 4),
                    "implied_label": implied_label,
                    "disclosed_label": disclosed_label,
                    "is_match": (implied_label == disclosed_label) if disclosed_label else None,
                    "mcap_coverage_pct": round(mcap_known_weight * 100.0, 2),
                }
            )

    return pd.DataFrame(results)

