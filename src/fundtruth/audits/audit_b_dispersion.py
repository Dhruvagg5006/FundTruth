from __future__ import annotations

import numpy as np
import pandas as pd


def compute_audit_b(
    schemes_df: pd.DataFrame,
    nav_df: pd.DataFrame,
    meta_df: pd.DataFrame,
) -> pd.DataFrame:
    """Compute rolling 1-year realized risk metrics and within-label percentiles."""
    active_schemes = schemes_df[
        (~schemes_df["is_index_proxy"]) & (schemes_df["amfi_scheme_code"].notna())
    ].copy()
    if active_schemes.empty or nav_df.empty:
        return pd.DataFrame()

    nav = nav_df.copy()
    nav["nav_date"] = pd.to_datetime(nav["nav_date"])
    nav = nav.sort_values(["scheme_code", "nav_date"])

    meta = meta_df.copy()
    meta["as_of_date"] = pd.to_datetime(meta["as_of_date"])

    # Only evaluate on scheme-months present in fact_portfolio_meta
    targets = meta.merge(
        active_schemes[["scheme_id", "amfi_scheme_code", "sebi_category"]],
        on="scheme_id",
        how="inner",
    )

    rows: list[dict] = []
    for _, t in targets.iterrows():
        as_of_dt = t["as_of_date"]
        code = str(t["amfi_scheme_code"])
        start_1y = as_of_dt - pd.Timedelta(days=365)

        s_nav = nav[
            (nav["scheme_code"] == code)
            & (nav["nav_date"] > start_1y)
            & (nav["nav_date"] <= as_of_dt)
        ].dropna(subset=["daily_return"])

        if len(s_nav) < 120:
            continue

        rets = s_nav["daily_return"].to_numpy(dtype=float)
        prices = s_nav["nav"].to_numpy(dtype=float)

        ann_vol = float(np.std(rets, ddof=1) * np.sqrt(252) * 100.0)
        downside = np.minimum(rets, 0.0)
        downside_vol = float(np.sqrt(np.mean(downside**2)) * np.sqrt(252) * 100.0)

        running_max = np.maximum.accumulate(prices)
        drawdowns = (prices / running_max) - 1.0
        max_dd = float(np.min(drawdowns) * 100.0)
        var_95 = float(np.percentile(rets, 5) * 100.0)

        rows.append(
            {
                "scheme_id": int(t["scheme_id"]),
                "as_of_date": as_of_dt.date(),
                "disclosed_label": t["scheme_riskometer"],
                "realized_vol_1y_pct": round(ann_vol, 2),
                "downside_vol_1y_pct": round(downside_vol, 2),
                "max_drawdown_1y_pct": round(max_dd, 2),
                "var_95_1d_pct": round(var_95, 2),
                "obs_days": len(rets),
            }
        )

    out = pd.DataFrame(rows)
    if out.empty:
        return out

    # Within-month & within-label percentile rank (0 to 100)
    out["label_vol_percentile"] = (
        out.groupby(["as_of_date", "disclosed_label"])["realized_vol_1y_pct"]
        .rank(pct=True)
        .mul(100.0)
        .round(1)
    )
    return out