from __future__ import annotations

import argparse
import csv
import io
from pathlib import Path

import pandas as pd
from sqlalchemy import text

from fundtruth.config.settings import settings
from fundtruth.db.session import engine

# Canonical scheme metadata: (amfi_scheme_code, sebi_category, benchmark_name, is_index_proxy)
SCHEME_CATALOG: dict[str, tuple[str | None, str, str, bool]] = {
    "HDFC ELSS - Tax Saver Fund": ("119060", "ELSS", "NIFTY 500", False),
    "HDFC Flexi Cap Fund": ("118955", "Flexi Cap", "NIFTY 500", False),
    "HDFC Large Cap Fund": ("119018", "Large Cap", "NIFTY 100", False),
    "HDFC Mid Cap Fund": ("118989", "Mid Cap", "NIFTY MIDCAP 150", False),
    "HDFC Small Cap Fund": ("130503", "Small Cap", "BSE 250 SmallCap Index", False),
    "HDFC Value Fund": ("118935", "Value", "NIFTY 500", False),
    "Motilal Oswal Elss Tax Saver Fund": ("133386", "ELSS", "NIFTY 500", False),
    "Motilal Oswal Flexicap Fund": ("129046", "Flexi Cap", "NIFTY 500", False),
    "Motilal Oswal Focused Fund": ("122389", "Focused", "NIFTY 500", False),
    "Motilal Oswal Large Cap Fund": (None, "Large Cap", "NIFTY 100", False),
    "Motilal Oswal Midcap Fund": (None, "Mid Cap", "NIFTY MIDCAP 150", False),
    "Nippon India ELSS Tax Saver Fund": ("118803", "ELSS", "NIFTY 500", False),
    "Nippon India Flexi Cap Fund": ("149094", "Flexi Cap", "NIFTY 500", False),
    "Nippon India Focused Fund": ("118692", "Focused", "BSE 500", False),
    "Nippon India Growth Mid Cap Fund": ("118668", "Mid Cap", "NIFTY MIDCAP 150", False),
    "Nippon India Large Cap Fund": ("118632", "Large Cap", "BSE 100", False),
    "Nippon India Multi Cap Fund": ("118650", "Multi Cap", "NIFTY 500", False),
    "Nippon India Small Cap Fund": ("118778", "Small Cap", "NIFTY SMALLCAP 250", False),
    "Nippon India Vision Large & Mid Cap Fund": ("118678", "Large & Mid Cap", "NIFTY 500", False),
    "Nippon India ETF Nifty 100": (None, "Index/ETF", "NIFTY 100", True),
    "Nippon India ETF Nifty Midcap 150": (None, "Index/ETF", "NIFTY MIDCAP 150", True),
    "Nippon India Index Fund - Nifty 50 Plan": ("118741", "Index/ETF", "NIFTY 50", True),
    "Nippon India Nifty Midcap 150 Index Fund": ("148726", "Index/ETF", "NIFTY MIDCAP 150", True),
    "Nippon India Nifty Smallcap 250 Index Fund": ("148519", "Index/ETF", "NIFTY SMALLCAP 250", True),
    "Parag Parikh ELSS Tax Saver Fund": ("147481", "ELSS", "NIFTY 500", False),
    "Parag Parikh Flexi Cap Fund": ("122639", "Flexi Cap", "NIFTY 500", False),
}


def copy_upsert(
    df: pd.DataFrame,
    table: str,
    columns: list[str],
    pk_cols: list[str],
) -> int:
    """Bulk load DataFrame into Postgres via COPY + ON CONFLICT DO UPDATE."""
    if df.empty:
        return 0

    sub = df[columns].copy()
    buf = io.StringIO()
    sub.to_csv(buf, index=False, header=False, na_rep="\\N", quoting=csv.QUOTE_MINIMAL)
    buf.seek(0)

    col_list = ", ".join(columns)
    pk_list = ", ".join(pk_cols)
    non_pk = [c for c in columns if c not in pk_cols]
    update_clause = ", ".join(f"{c} = EXCLUDED.{c}" for c in non_pk)
    conflict_action = f"DO UPDATE SET {update_clause}" if non_pk else "DO NOTHING"
    tmp = f"tmp_{table}"

    raw_conn = engine.raw_connection()
    try:
        with raw_conn.cursor() as cur:
            cur.execute(f"CREATE TEMP TABLE {tmp} (LIKE {table} INCLUDING DEFAULTS) ON COMMIT DROP")
            with cur.copy(
                f"COPY {tmp} ({col_list}) FROM STDIN WITH (FORMAT CSV, NULL '\\N')"
            ) as copy:
                while chunk := buf.read(65536):
                    copy.write(chunk)
            cur.execute(
                f"INSERT INTO {table} ({col_list}) SELECT {col_list} FROM {tmp} "
                f"ON CONFLICT ({pk_list}) {conflict_action}"
            )
        raw_conn.commit()
    finally:
        raw_conn.close()
    return len(sub)


def run_load_warehouse(staging_root: Path) -> dict[str, int]:
    """Load all staging clean Parquet tables into PostgreSQL."""
    clean = staging_root / "clean"
    counts: dict[str, int] = {}

    # 1. dim_scheme
    holdings = pd.read_parquet(clean / "holdings_monthly.parquet")
    schemes = holdings[["amc", "scheme_name"]].drop_duplicates().copy()
    schemes["amfi_scheme_code"] = schemes["scheme_name"].map(
        lambda s: SCHEME_CATALOG.get(s, (None, "", "", False))[0]
    )
    schemes["sebi_category"] = schemes["scheme_name"].map(
        lambda s: SCHEME_CATALOG.get(s, (None, "Unknown", "", False))[1]
    )
    schemes["benchmark_name"] = schemes["scheme_name"].map(
        lambda s: SCHEME_CATALOG.get(s, (None, "", "", False))[2]
    )
    schemes["is_index_proxy"] = schemes["scheme_name"].map(
        lambda s: SCHEME_CATALOG.get(s, (None, "", "", False))[3]
    )
    counts["dim_scheme"] = copy_upsert(
        schemes,
        "dim_scheme",
        ["amc", "scheme_name", "amfi_scheme_code", "sebi_category", "benchmark_name", "is_index_proxy"],
        ["scheme_name"],
    )

    with engine.connect() as conn:
        scheme_rows = conn.execute(text("SELECT scheme_name, scheme_id FROM dim_scheme")).fetchall()
    scheme_id_map = {name: sid for name, sid in scheme_rows}

    # 2. dim_security
    isin_df = pd.read_parquet(clean / "isin_master.parquet")
    isin_df["security_name"] = isin_df["security_name"].fillna(isin_df["isin"])
    counts["dim_security"] = copy_upsert(
        isin_df,
        "dim_security",
        ["isin", "security_name", "nse_symbol", "bse_symbol", "bse_scrip_code"],
        ["isin"],
    )

    # 3. dim_amfi_mcap_tier
    mcap_df = pd.read_parquet(clean / "amfi_mcap_tiers.parquet")
    counts["dim_amfi_mcap_tier"] = copy_upsert(
        mcap_df,
        "dim_amfi_mcap_tier",
        ["period_end_date", "isin", "company_name", "avg_mcap_cr", "sebi_tier"],
        ["period_end_date", "isin"],
    )

    # 4. fact_holdings_monthly
    holdings["scheme_id"] = holdings["scheme_name"].map(scheme_id_map)
    counts["fact_holdings_monthly"] = copy_upsert(
        holdings,
        "fact_holdings_monthly",
        [
            "scheme_id",
            "as_of_date",
            "isin",
            "asset_class",
            "instrument_name",
            "industry",
            "quantity",
            "market_value_lacs",
            "weight_pct",
            "source_file",
        ],
        ["scheme_id", "as_of_date", "isin"],
    )

    # 5. fact_portfolio_meta
    meta_df = pd.read_parquet(clean / "portfolio_meta.parquet")
    meta_df["scheme_id"] = meta_df["scheme_name"].map(scheme_id_map)
    meta_df = meta_df.dropna(subset=["scheme_id"]).drop_duplicates(subset=["scheme_id", "as_of_date"])
    for col in ["benchmark_name", "scheme_riskometer", "benchmark_riskometer"]:
        if col not in meta_df.columns:
            meta_df[col] = None
    if "cash_pct" not in meta_df.columns:
        meta_df["cash_pct"] = 0.0
    meta_df["cash_pct"] = meta_df["cash_pct"].fillna(0.0)
    meta_df["scheme_id"] = meta_df["scheme_id"].astype(int)
    counts["fact_portfolio_meta"] = copy_upsert(
        meta_df,
        "fact_portfolio_meta",
        [
            "scheme_id",
            "as_of_date",
            "benchmark_name",
            "scheme_riskometer",
            "benchmark_riskometer",
            "equity_weight_pct",
            "cash_pct",
            "holdings_count",
            "source_file",
        ],
        ["scheme_id", "as_of_date"],
    )

    # 6. fact_nav_daily
    nav_df = pd.read_parquet(clean / "nav_daily.parquet")
    counts["fact_nav_daily"] = copy_upsert(
        nav_df,
        "fact_nav_daily",
        ["scheme_code", "nav_date", "scheme_name", "nav", "daily_return"],
        ["scheme_code", "nav_date"],
    )

    # 7. fact_ter_monthly
    ter_df = pd.read_parquet(clean / "ter_monthly.parquet")
    counts["fact_ter_monthly"] = copy_upsert(
        ter_df,
        "fact_ter_monthly",
        ["nsdl_code", "scheme_name", "ter_month", "scheme_category", "regular_ter_pct", "direct_ter_pct"],
        ["nsdl_code", "scheme_name", "ter_month"],
    )

    # 8. fact_stock_price_daily
    prices_df = pd.read_parquet(clean / "stock_prices_daily.parquet")
    counts["fact_stock_price_daily"] = copy_upsert(
        prices_df,
        "fact_stock_price_daily",
        [
            "isin",
            "trade_date",
            "exchange",
            "open_price",
            "high_price",
            "low_price",
            "close_price",
            "volume",
            "turnover_inr",
            "num_trades",
        ],
        ["isin", "trade_date", "exchange"],
    )

    # 9. fact_benchmark_price_daily
    bench_df = pd.read_parquet(clean / "benchmark_prices_daily.parquet")
    counts["fact_benchmark_price_daily"] = copy_upsert(
        bench_df,
        "fact_benchmark_price_daily",
        ["index_name", "trade_date", "close_value", "daily_return", "source"],
        ["index_name", "trade_date"],
    )
    return counts


def main() -> None:
    parser = argparse.ArgumentParser(description="Load clean Parquet staging tables into PostgreSQL.")
    parser.add_argument("--staging-root", type=Path, default=settings.staging_data_dir)
    args = parser.parse_args()
    summary = run_load_warehouse(args.staging_root)
    print("Warehouse load summary:", summary)


if __name__ == "__main__":
    main()