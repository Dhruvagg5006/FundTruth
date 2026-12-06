from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

from fundtruth.ingestion.adapters.common import classify_isin
from fundtruth.ingestion.adapters.hdfc import parse_hdfc_portfolio
from fundtruth.ingestion.adapters.motilal import parse_motilal_portfolio
from fundtruth.ingestion.adapters.nippon import parse_nippon_workbook
from fundtruth.ingestion.adapters.ppfas import parse_ppfas_portfolio
from fundtruth.quality.holdings_checks import validate_and_split_holdings

# Canonicalize historical scheme renames
SCHEME_NAME_ALIASES: dict[str, str] = {
    "HDFC ELSS Tax saver": "HDFC ELSS - Tax Saver Fund",
    "Motilal Oswal Large Cap Fund": "Motilal Oswal Large Cap Fund",
}


def run_ingest_portfolios(raw_root: Path, staging_root: Path) -> dict[str, int]:
    """Ingest all AMC portfolios, validate via Pandera, and write clean/quarantine Parquet."""
    frames: list[pd.DataFrame] = []
    metas: list[dict] = []

    for fp in sorted((raw_root / "amc_portfolios" / "hdfc").glob("*.xlsx")):
        df, meta = parse_hdfc_portfolio(fp)
        frames.append(df)
        metas.append(meta)

    for fp in sorted((raw_root / "amc_portfolios" / "nippon").glob("*")):
        df, m_list = parse_nippon_workbook(fp)
        frames.append(df)
        metas.extend(m_list)

    for fp in sorted((raw_root / "amc_portfolios" / "ppfas").glob("*")):
        df, meta = parse_ppfas_portfolio(fp)
        frames.append(df)
        metas.append(meta)

    for fp in sorted((raw_root / "amc_portfolios" / "motilal_oswal").glob("*.xlsx")):
        df, meta = parse_motilal_portfolio(fp)
        frames.append(df)
        metas.append(meta)

    combined = pd.concat([f for f in frames if not f.empty], ignore_index=True)
    combined["raw_scheme_name"] = combined["scheme_name"]
    combined["scheme_name"] = combined["scheme_name"].replace(SCHEME_NAME_ALIASES)

    if "asset_class" not in combined.columns:
        combined["asset_class"] = combined["isin"].map(classify_isin)
    else:
        missing = combined["asset_class"].isna()
        combined.loc[missing, "asset_class"] = combined.loc[missing, "isin"].map(classify_isin)

    # Deduplicate same ISIN within same scheme-month (e.g., if listed in 2 tranches)
    combined = (
        combined.groupby(
            ["amc", "scheme_name", "as_of_date", "isin", "asset_class"],
            as_index=False,
        )
        .agg(
            {
                "raw_scheme_name": "first",
                "instrument_name": "first",
                "industry": "first",
                "quantity": "sum",
                "market_value_lacs": "sum",
                "weight_pct": "sum",
                "source_file": "first",
            }
        )
    )

    clean_df, quarantine_df = validate_and_split_holdings(combined)

    clean_dir = staging_root / "clean"
    quarantine_dir = staging_root / "quarantine"
    clean_dir.mkdir(parents=True, exist_ok=True)
    quarantine_dir.mkdir(parents=True, exist_ok=True)

    clean_df.to_parquet(clean_dir / "holdings_monthly.parquet", index=False)
    quarantine_df.to_parquet(quarantine_dir / "holdings_quarantine.parquet", index=False)

    meta_df = pd.DataFrame(metas)
    if not meta_df.empty and "scheme_name" in meta_df.columns:
        meta_df["scheme_name"] = meta_df["scheme_name"].replace(SCHEME_NAME_ALIASES)
    meta_df.to_parquet(clean_dir / "portfolio_meta.parquet", index=False)

    return {
        "clean_rows": len(clean_df),
        "quarantine_rows": len(quarantine_df),
        "clean_scheme_months": int(
            clean_df[["amc", "scheme_name", "as_of_date"]].drop_duplicates().shape[0]
        ),
        "unique_schemes": int(clean_df["scheme_name"].nunique()),
        "unique_isins": int(clean_df["isin"].nunique()),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Ingest and validate AMC monthly portfolios.")
    parser.add_argument("--raw-root", type=Path, default=Path("data/raw"))
    parser.add_argument("--staging-root", type=Path, default=Path("data/staging"))
    args = parser.parse_args()
    summary = run_ingest_portfolios(args.raw_root, args.staging_root)
    print("Portfolio ingestion summary:", summary)


if __name__ == "__main__":
    main()