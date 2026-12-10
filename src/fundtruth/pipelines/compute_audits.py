from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

from fundtruth.audits.audit_a_riskometer import compute_audit_a
from fundtruth.audits.audit_b_dispersion import compute_audit_b
from fundtruth.audits.audit_c_activeness import compute_audit_c
from fundtruth.config.settings import settings
from fundtruth.db.session import engine
from fundtruth.ingestion.adapters.motilal import parse_motilal_portfolio
from fundtruth.pipelines.load_warehouse import copy_upsert


def run_compute_audits(raw_root: Path) -> dict[str, int]:
    """Read core tables from PostgreSQL, run Audits A/B/C, and load mart tables."""
    schemes_df = pd.read_sql("SELECT * FROM dim_scheme", engine)
    holdings_df = pd.read_sql("SELECT * FROM fact_holdings_monthly", engine)
    meta_df = pd.read_sql("SELECT * FROM fact_portfolio_meta", engine)
    mcap_df = pd.read_sql("SELECT * FROM dim_amfi_mcap_tier", engine)
    prices_df = pd.read_sql(
        "SELECT isin, trade_date, exchange, close_price, turnover_inr FROM fact_stock_price_daily",
        engine,
    )
    nav_df = pd.read_sql("SELECT * FROM fact_nav_daily", engine)
    ter_df = pd.read_sql("SELECT * FROM fact_ter_monthly", engine)
    bench_prices_df = pd.read_sql("SELECT * FROM fact_benchmark_price_daily", engine)

    # Active equity schemes only for Audit A/B/C marts
    active_ids = set(schemes_df.loc[~schemes_df["is_index_proxy"], "scheme_id"])
    active_holdings = holdings_df[holdings_df["scheme_id"].isin(active_ids)].copy()

    # Load Motilal Oswal Nifty 500 Index Fund weights for Audit C Nifty 500 proxy
    extra_bench = pd.DataFrame()
    yo18 = raw_root / "benchmarks" / "mo_portfolio_oct2026_YO18.xlsx"
    if yo18.exists():
        extra_bench, _ = parse_motilal_portfolio(yo18)
        extra_bench["scheme_name"] = "Motilal Oswal Nifty 500 Index Fund"

    # Run Audits A, B, C
    mart_a = compute_audit_a(active_holdings, meta_df, mcap_df, prices_df)
    mart_b = compute_audit_b(schemes_df, nav_df, meta_df)
    mart_c = compute_audit_c(
        schemes_df, holdings_df, nav_df, bench_prices_df, ter_df, extra_bench_holdings=extra_bench
    )

    counts = {
        "mart_audit_a": copy_upsert(
            mart_a,
            "mart_audit_a",
            [
                "scheme_id",
                "as_of_date",
                "mcap_component",
                "vol_component",
                "liq_proxy_component",
                "reconstructed_score",
                "score_optimistic",
                "score_conservative",
                "implied_label",
                "disclosed_label",
                "is_match",
                "mcap_coverage_pct",
            ],
            ["scheme_id", "as_of_date"],
        ),
        "mart_audit_b": copy_upsert(
            mart_b,
            "mart_audit_b",
            [
                "scheme_id",
                "as_of_date",
                "disclosed_label",
                "realized_vol_1y_pct",
                "downside_vol_1y_pct",
                "max_drawdown_1y_pct",
                "var_95_1d_pct",
                "obs_days",
                "label_vol_percentile",
            ],
            ["scheme_id", "as_of_date"],
        ),
        "mart_audit_c": copy_upsert(
            mart_c,
            "mart_audit_c",
            [
                "scheme_id",
                "as_of_date",
                "benchmark_name",
                "benchmark_proxy",
                "active_share_pct",
                "tracking_error_1y_pct",
                "direct_ter_pct",
                "active_fee_ratio",
            ],
            ["scheme_id", "as_of_date"],
        ),
    }
    return counts


def main() -> None:
    parser = argparse.ArgumentParser(description="Compute Audits A, B, and C into Postgres marts.")
    parser.add_argument("--raw-root", type=Path, default=settings.raw_data_dir)
    args = parser.parse_args()
    summary = run_compute_audits(args.raw_root)
    print("Audit computation summary:", summary)


if __name__ == "__main__":
    main()