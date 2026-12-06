from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

from fundtruth.ingestion.adapters.amfi import (
    parse_amfi_mcap_excel,
    parse_amfi_ter_excel,
    parse_mfapi_nav_json,
)


def run_ingest_fund_reference(raw_root: Path, staging_root: Path) -> dict[str, int]:
    """Ingest AMFI NAV histories, half-yearly market-cap tiers, and monthly TERs."""
    clean_dir = staging_root / "clean"
    clean_dir.mkdir(parents=True, exist_ok=True)

    nav_frames = [
        parse_mfapi_nav_json(p) for p in sorted((raw_root / "amfi_nav_history").glob("*.json"))
    ]
    nav_df = pd.concat([f for f in nav_frames if not f.empty], ignore_index=True)
    nav_df = nav_df.drop_duplicates(subset=["scheme_code", "nav_date"])
    nav_df.to_parquet(clean_dir / "nav_daily.parquet", index=False)

    mcap_frames = [
        parse_amfi_mcap_excel(p) for p in sorted((raw_root / "amfi_mcap").glob("*.xlsx"))
    ]
    mcap_df = pd.concat([f for f in mcap_frames if not f.empty], ignore_index=True)
    mcap_df = mcap_df.drop_duplicates(subset=["period_end_date", "isin"])
    mcap_df.to_parquet(clean_dir / "amfi_mcap_tiers.parquet", index=False)

    ter_frames = [
        parse_amfi_ter_excel(p) for p in sorted((raw_root / "amfi_ter").glob("*.xlsx"))
    ]
    ter_df = pd.concat([f for f in ter_frames if not f.empty], ignore_index=True)
    ter_df = ter_df.drop_duplicates(subset=["nsdl_code", "scheme_name", "ter_month"])
    ter_df.to_parquet(clean_dir / "ter_monthly.parquet", index=False)

    return {
        "nav_rows": len(nav_df),
        "nav_schemes": int(nav_df["scheme_code"].nunique()),
        "mcap_rows": len(mcap_df),
        "mcap_periods": int(mcap_df["period_end_date"].nunique()),
        "ter_rows": len(ter_df),
        "ter_months": int(ter_df["ter_month"].nunique()),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Ingest AMFI NAV, Market-Cap, and TER data.")
    parser.add_argument("--raw-root", type=Path, default=Path("data/raw"))
    parser.add_argument("--staging-root", type=Path, default=Path("data/staging"))
    args = parser.parse_args()
    summary = run_ingest_fund_reference(args.raw_root, args.staging_root)
    print("Fund reference summary:", summary)


if __name__ == "__main__":
    main()