from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

from fundtruth.ingestion.adapters.market import (
    build_isin_master,
    parse_bse_bhavcopy_file,
    parse_bse_index_history_json,
    parse_nse_bhavcopy_file,
    parse_yahoo_equity_json,
)


def run_ingest_market_data(raw_root: Path, staging_root: Path) -> dict[str, int]:
    """Build ISIN master, stitch NSE+BSE+YF equity prices, and parse benchmark series."""
    clean_dir = staging_root / "clean"
    clean_dir.mkdir(parents=True, exist_ok=True)

    # 1. Build ISIN master & target universe from holdings + Nifty 500
    isin_master = build_isin_master(raw_root, clean_dir)
    isin_master.to_parquet(clean_dir / "isin_master.parquet", index=False)

    target_isins: set[str] = set()
    holdings_pq = clean_dir / "holdings_monthly.parquet"
    if holdings_pq.exists():
        hdf = pd.read_parquet(holdings_pq, columns=["isin"])
        target_isins.update(hdf["isin"].dropna().unique().tolist())

    for csv_fp in (raw_root / "benchmarks").glob("ind_nifty*list.csv"):
        bdf = pd.read_csv(csv_fp, usecols=["ISIN Code"], dtype=str)
        target_isins.update(bdf["ISIN Code"].str.strip().dropna().tolist())

    target_isins = {i for i in target_isins if i.startswith("INE")}
    sym_to_isin = {
        row["nse_symbol"]: row["isin"]
        for _, row in isin_master.iterrows()
        if row["nse_symbol"] and row["isin"] in target_isins
    }

    # 2. Parse NSE (2023-2024), BSE (2025-2026), and Yahoo Finance (2023-2026)
    price_frames: list[pd.DataFrame] = []
    for fp in sorted((raw_root / "nse_bhavcopy").glob("sec_bhavdata_full_*.csv")):
        df = parse_nse_bhavcopy_file(fp, sym_to_isin)
        if not df.empty:
            price_frames.append(df)

    for fp in sorted((raw_root / "bse_bhavcopy").glob("*.CSV")):
        df = parse_bse_bhavcopy_file(fp, target_isins)
        if not df.empty:
            price_frames.append(df)

    yf_dir = raw_root / "yahoo_finance"
    for sym, isin in sym_to_isin.items():
        yp = yf_dir / f"{sym}.NS.json"
        if yp.exists():
            df = parse_yahoo_equity_json(yp, isin)
            if not df.empty:
                price_frames.append(df)

    prices_df = pd.concat(price_frames, ignore_index=True)
    prices_df = prices_df.drop_duplicates(subset=["isin", "trade_date", "exchange"])
    prices_df.to_parquet(clean_dir / "stock_prices_daily.parquet", index=False)

    # 3. Parse BSE + Yahoo benchmark index series
    bench_frames: list[pd.DataFrame] = []
    for slug, name in [
        ("bse_250_smallcap", "BSE 250 SmallCap Index"),
        ("bse_100", "BSE 100"),
        ("bse_500", "BSE 500"),
    ]:
        jp = raw_root / "benchmarks" / f"{slug}_history_20231201_20261204.json"
        if jp.exists():
            bench_frames.append(parse_bse_index_history_json(jp, name))

    for fn, name in [
        ("IDX_CRSLDX.json", "NIFTY 500"),
        ("IDX_CNX100.json", "NIFTY 100"),
        ("IDX_NSMIDCP.json", "NIFTY MIDCAP"),
        ("IDX_NSEI.json", "NIFTY 50"),
    ]:
        yp = yf_dir / fn
        if yp.exists():
            ydf = parse_yahoo_equity_json(yp, name)
            if not ydf.empty:
                ydf = ydf.sort_values("trade_date")
                bench_frames.append(
                    pd.DataFrame(
                        {
                            "index_name": name,
                            "trade_date": ydf["trade_date"],
                            "close_value": ydf["close_price"],
                            "daily_return": ydf["close_price"].pct_change(),
                            "source": "YAHOO_FINANCE",
                        }
                    )
                )

    bench_df = pd.concat([f for f in bench_frames if not f.empty], ignore_index=True)
    bench_df = bench_df.drop_duplicates(subset=["index_name", "trade_date"])
    bench_df.to_parquet(clean_dir / "benchmark_prices_daily.parquet", index=False)

    return {
        "isin_master_rows": len(isin_master),
        "stock_price_rows": len(prices_df),
        "stock_price_isins": int(prices_df["isin"].nunique()),
        "benchmark_price_rows": len(bench_df),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Ingest NSE/BSE/YF equity prices and benchmarks.")
    parser.add_argument("--raw-root", type=Path, default=Path("data/raw"))
    parser.add_argument("--staging-root", type=Path, default=Path("data/staging"))
    args = parser.parse_args()
    summary = run_ingest_market_data(args.raw_root, args.staging_root)
    print("Market data summary:", summary)


if __name__ == "__main__":
    main()