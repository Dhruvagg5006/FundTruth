from __future__ import annotations

import numpy as np
import pandas as pd

# Map each benchmark name to (index_proxy_scheme_name_in_holdings, benchmark_price_key)
BENCHMARK_PROXY_MAP: dict[str, tuple[str, str]] = {
    "NIFTY 100": ("Nippon India ETF Nifty 100", "NIFTY 100"),
    "BSE 100": ("Nippon India ETF Nifty 100", "BSE 100"),
    "NIFTY MIDCAP 150": ("Nippon India Nifty Midcap 150 Index Fund", "NIFTY MIDCAP"),
    "NIFTY SMALLCAP 250": ("Nippon India Nifty Smallcap 250 Index Fund", "BSE 250 SmallCap Index"),
    "BSE 250 SmallCap Index": ("Nippon India Nifty Smallcap 250 Index Fund", "BSE 250 SmallCap Index"),
    "NIFTY 500": ("Motilal Oswal Nifty 500 Index Fund", "NIFTY 500"),
    "BSE 500": ("Motilal Oswal Nifty 500 Index Fund", "BSE 500"),
}


def compute_active_share(fund_weights: dict[str, float], bench_weights: dict[str, float]) -> float:
    """Compute Active Share (%) = 0.5 * sum(|w_fund - w_bench|) on normalized equity weights."""
    f_sum = sum(fund_weights.values())
    b_sum = sum(bench_weights.values())
    if f_sum <= 0 or b_sum <= 0:
        return float("nan")

    all_isins = set(fund_weights) | set(bench_weights)
    diff_sum = sum(
        abs((fund_weights.get(i, 0.0) / f_sum) - (bench_weights.get(i, 0.0) / b_sum))
        for i in all_isins
    )
    return round(0.5 * diff_sum * 100.0, 2)


def _lookup_ter(ter_df: pd.DataFrame, scheme_name: str, as_of_dt: pd.Timestamp) -> float | None:
    """Match scheme Direct TER (%) by month, falling back to nearest available month."""
    if ter_df.empty:
        return None
    target_ym = as_of_dt.strftime("%Y-%m")
    # Match exact or normalized scheme name
    norm_target = scheme_name.lower().replace(" - ", " ").replace("flexicap", "flexi cap")
    sub = ter_df[
        ter_df["scheme_name"]
        .str.lower()
        .str.replace(" - ", " ", regex=False)
        .str.replace("flexicap", "flexi cap", regex=False)
        == norm_target
    ]
    if sub.empty:
        return None
    exact = sub[sub["ter_month"] == target_ym]
    if not exact.empty:
        return float(exact["direct_ter_pct"].iloc[0])
    return float(sub.sort_values("ter_month")["direct_ter_pct"].iloc[-1])


def compute_audit_c(
    schemes_df: pd.DataFrame,
    holdings_df: pd.DataFrame,
    nav_df: pd.DataFrame,
    bench_prices_df: pd.DataFrame,
    ter_df: pd.DataFrame,
    extra_bench_holdings: pd.DataFrame | None = None,
) -> pd.DataFrame:
    """Compute monthly Active Share, 1Y Tracking Error, and TER efficiency per active scheme."""
    active_schemes = schemes_df[~schemes_df["is_index_proxy"]].copy()
    if active_schemes.empty or holdings_df.empty:
        return pd.DataFrame()

    # Build combined benchmark holdings lookup (Nippon index funds + optional Motilal Nifty 500)
    hdf = holdings_df[holdings_df["asset_class"] == "INDIAN_EQUITY"].copy()
    hdf["as_of_date"] = pd.to_datetime(hdf["as_of_date"])

    scheme_name_map = schemes_df.set_index("scheme_id")["scheme_name"].to_dict()
    hdf["scheme_name"] = hdf["scheme_id"].map(scheme_name_map)

    bench_parts = [hdf[hdf["scheme_name"].isin({v[0] for v in BENCHMARK_PROXY_MAP.values()})]]
    if extra_bench_holdings is not None and not extra_bench_holdings.empty:
        eb = extra_bench_holdings[extra_bench_holdings["asset_class"] == "INDIAN_EQUITY"].copy()
        eb["as_of_date"] = pd.to_datetime(eb["as_of_date"])
        bench_parts.append(eb)
    bench_holdings = pd.concat(bench_parts, ignore_index=True)

    nav = nav_df.copy()
    nav["nav_date"] = pd.to_datetime(nav["nav_date"])
    bp = bench_prices_df.copy()
    bp["trade_date"] = pd.to_datetime(bp["trade_date"])

    active_hdf = hdf.merge(
        active_schemes[["scheme_id", "amfi_scheme_code", "benchmark_name"]],
        on="scheme_id",
        how="inner",
    )

    results: list[dict] = []
    for (scheme_id, as_of_dt), grp in active_hdf.groupby(["scheme_id", "as_of_date"], sort=True):
        s_name = scheme_name_map[scheme_id]
        b_name = str(grp["benchmark_name"].iloc[0] or "")
        amfi_code = grp["amfi_scheme_code"].iloc[0]

        proxy_scheme, price_idx = BENCHMARK_PROXY_MAP.get(b_name, ("", ""))

        # 1. Active Share vs nearest available benchmark holdings date
        active_share = None
        b_sub = bench_holdings[bench_holdings["scheme_name"] == proxy_scheme]
        if not b_sub.empty:
            avail_dates = sorted(b_sub["as_of_date"].unique())
            nearest_dt = min(avail_dates, key=lambda d: abs((d - as_of_dt).days))
            b_slice = b_sub[b_sub["as_of_date"] == nearest_dt]
            f_w = grp.groupby("isin")["weight_pct"].sum().to_dict()
            b_w = b_slice.groupby("isin")["weight_pct"].sum().to_dict()
            active_share = compute_active_share(f_w, b_w)

        # 2. 1-year Tracking Error (%) vs benchmark index daily return
        te_1y = None
        if pd.notna(amfi_code) and price_idx:
            start_1y = as_of_dt - pd.Timedelta(days=365)
            f_nav = nav[
                (nav["scheme_code"] == str(amfi_code))
                & (nav["nav_date"] > start_1y)
                & (nav["nav_date"] <= as_of_dt)
            ][["nav_date", "daily_return"]].rename(columns={"nav_date": "dt", "daily_return": "f_ret"})
            b_ret = bp[
                (bp["index_name"] == price_idx)
                & (bp["trade_date"] > start_1y)
                & (bp["trade_date"] <= as_of_dt)
            ][["trade_date", "daily_return"]].rename(columns={"trade_date": "dt", "daily_return": "b_ret"})

            merged = f_nav.merge(b_ret, on="dt", how="inner").dropna()
            if len(merged) >= 120:
                diff = (merged["f_ret"] - merged["b_ret"]).to_numpy(dtype=float)
                te_1y = round(float(np.std(diff, ddof=1) * np.sqrt(252) * 100.0), 2)

        # 3. Direct TER & Active Fee Ratio
        ter_pct = _lookup_ter(ter_df, s_name, as_of_dt)
        active_fee_ratio = (
            round(ter_pct / (active_share / 100.0), 2)
            if (ter_pct is not None and active_share and active_share > 0)
            else None
        )

        results.append(
            {
                "scheme_id": int(scheme_id),
                "as_of_date": as_of_dt.date(),
                "benchmark_name": b_name,
                "benchmark_proxy": proxy_scheme or None,
                "active_share_pct": active_share,
                "tracking_error_1y_pct": te_1y,
                "direct_ter_pct": round(ter_pct, 3) if ter_pct is not None else None,
                "active_fee_ratio": active_fee_ratio,
            }
        )

    return pd.DataFrame(results)