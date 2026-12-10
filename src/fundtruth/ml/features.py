from __future__ import annotations

import numpy as np
import pandas as pd

FEATURE_COLS: list[str] = [
    "mcap_component",
    "vol_component",
    "liq_proxy_component",
    "reconstructed_score",
    "equity_weight_pct",
    "cash_pct",
    "holdings_count",
    "top10_weight_pct",
    "hhi_concentration",
    "trailing_vol_63d_pct",
    "trailing_vol_252d_pct",
    "max_drawdown_1y_pct",
    "active_share_pct",
    "direct_ter_pct",
]


def build_ml_dataset(
    schemes_df: pd.DataFrame,
    holdings_df: pd.DataFrame,
    meta_df: pd.DataFrame,
    nav_df: pd.DataFrame,
    mart_a_df: pd.DataFrame,
    mart_b_df: pd.DataFrame,
    mart_c_df: pd.DataFrame,
) -> pd.DataFrame:
    """Build leakage-free scheme-month feature matrix and 3-month forward volatility target."""
    active_schemes = schemes_df[
        (~schemes_df["is_index_proxy"]) & (schemes_df["amfi_scheme_code"].notna())
    ][["scheme_id", "scheme_name", "amfi_scheme_code", "sebi_category"]].copy()

    # Portfolio concentration features from holdings
    hdf = holdings_df.copy()
    hdf["as_of_date"] = pd.to_datetime(hdf["as_of_date"])

    conc_rows: list[dict] = []
    for (sid, dt), grp in hdf.groupby(["scheme_id", "as_of_date"]):
        weights = np.sort(grp["weight_pct"].to_numpy(dtype=float))[::-1]
        top10 = float(weights[:10].sum())
        w_frac = weights / 100.0
        hhi = float(np.sum(w_frac**2))
        conc_rows.append(
            {
                "scheme_id": int(sid),
                "as_of_date": dt,
                "top10_weight_pct": round(top10, 2),
                "hhi_concentration": round(hhi, 4),
            }
        )
    conc_df = pd.DataFrame(conc_rows)

    # Merge Audit A, B, C + Meta + Concentration
    base = mart_a_df.copy()
    base["as_of_date"] = pd.to_datetime(base["as_of_date"])
    base = base.merge(active_schemes, on="scheme_id", how="inner")

    meta = meta_df[["scheme_id", "as_of_date", "equity_weight_pct", "cash_pct", "holdings_count"]].copy()
    meta["as_of_date"] = pd.to_datetime(meta["as_of_date"])
    base = base.merge(meta, on=["scheme_id", "as_of_date"], how="left")
    base = base.merge(conc_df, on=["scheme_id", "as_of_date"], how="left")

    mb = mart_b_df[["scheme_id", "as_of_date", "realized_vol_1y_pct", "max_drawdown_1y_pct"]].copy()
    mb["as_of_date"] = pd.to_datetime(mb["as_of_date"])
    mb = mb.rename(columns={"realized_vol_1y_pct": "trailing_vol_252d_pct"})
    base = base.merge(mb, on=["scheme_id", "as_of_date"], how="left")

    mc = mart_c_df[["scheme_id", "as_of_date", "active_share_pct", "direct_ter_pct"]].copy()
    mc["as_of_date"] = pd.to_datetime(mc["as_of_date"])
    base = base.merge(mc, on=["scheme_id", "as_of_date"], how="left")

    # Compute trailing 63d vol and strictly future 63d forward vol from NAV returns
    nav = nav_df.copy()
    nav["nav_date"] = pd.to_datetime(nav["nav_date"])
    nav = nav.sort_values(["scheme_code", "nav_date"])

    trailing_63: list[float | None] = []
    forward_63: list[float | None] = []

    for _, row in base.iterrows():
        code = str(row["amfi_scheme_code"])
        dt = row["as_of_date"]

        s_nav = nav[nav["scheme_code"] == code]
        past = s_nav[(s_nav["nav_date"] > dt - pd.Timedelta(days=95)) & (s_nav["nav_date"] <= dt)]
        past_rets = past["daily_return"].dropna().to_numpy(dtype=float)
        t_vol = float(np.std(past_rets, ddof=1) * np.sqrt(252) * 100.0) if len(past_rets) >= 40 else None
        trailing_63.append(round(t_vol, 3) if t_vol is not None else None)

        # Target strictly AFTER as_of_date (no leakage!)
        fut = s_nav[(s_nav["nav_date"] > dt) & (s_nav["nav_date"] <= dt + pd.Timedelta(days=95))]
        fut_rets = fut["daily_return"].dropna().to_numpy(dtype=float)
        f_vol = float(np.std(fut_rets, ddof=1) * np.sqrt(252) * 100.0) if len(fut_rets) >= 40 else None
        forward_63.append(round(f_vol, 3) if f_vol is not None else None)

    base["trailing_vol_63d_pct"] = trailing_63
    base["forward_vol_63d_pct"] = forward_63
    return base.dropna(subset=["forward_vol_63d_pct", "trailing_vol_63d_pct"]).sort_values(
        ["as_of_date", "scheme_id"]
    )