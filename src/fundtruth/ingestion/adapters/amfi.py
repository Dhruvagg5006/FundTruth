from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path

import openpyxl
import pandas as pd

from fundtruth.ingestion.adapters.common import to_float


def parse_mfapi_nav_json(json_path: Path) -> pd.DataFrame:
    """Parse one mfapi.in scheme JSON into daily NAV rows."""
    payload = json.loads(json_path.read_text(encoding="utf-8"))
    meta = payload.get("meta", {})
    rows = payload.get("data", [])
    if not rows:
        return pd.DataFrame()

    df = pd.DataFrame(rows)
    df["nav_date"] = pd.to_datetime(df["date"], format="%d-%m-%Y").dt.strftime("%Y-%m-%d")
    df["nav"] = pd.to_numeric(df["nav"], errors="coerce")
    df = df.dropna(subset=["nav"]).query("nav > 0").copy()
    df["scheme_code"] = str(meta.get("scheme_code") or json_path.stem.split("_")[0])
    df["scheme_name"] = str(meta.get("scheme_name") or json_path.stem)
    df["fund_house"] = str(meta.get("fund_house") or "")
    df["scheme_category"] = str(meta.get("scheme_category") or "")
    df = df.sort_values("nav_date").drop_duplicates(subset=["scheme_code", "nav_date"])
    df["daily_return"] = df["nav"].pct_change()
    return df[
        ["scheme_code", "scheme_name", "fund_house", "scheme_category", "nav_date", "nav", "daily_return"]
    ]


def parse_amfi_mcap_excel(xlsx_path: Path) -> pd.DataFrame:
    """Parse one AMFI half-yearly Market Cap categorization workbook."""
    m = re.search(r"(\d{2}[A-Za-z]{3}\d{4})", xlsx_path.name)
    if not m:
        raise ValueError(f"Could not parse period date from {xlsx_path.name}")
    period_end = datetime.strptime(m.group(1), "%d%b%Y").strftime("%Y-%m-%d")

    with xlsx_path.open("rb") as fh:
        wb = openpyxl.load_workbook(fh, read_only=True, data_only=True)
        rows = list(wb[wb.sheetnames[0]].iter_rows(values_only=True))
        wb.close()

    header_idx = None
    col_map: dict[str, int] = {}
    for idx, row in enumerate(rows[:10]):
        cells = [str(c).strip() if c is not None else "" for c in row]
        if "ISIN" in cells and any("Categorization" in c for c in cells):
            header_idx = idx
            for c_idx, val in enumerate(cells):
                if val == "ISIN":
                    col_map["isin"] = c_idx
                elif "Company name" in val:
                    col_map["company_name"] = c_idx
                elif "NSE Symbol" in val:
                    col_map["nse_symbol"] = c_idx
                elif "BSE Symbol" in val:
                    col_map["bse_symbol"] = c_idx
                elif "Average of All Exchanges" in val:
                    col_map["avg_mcap_cr"] = c_idx
                elif "Categorization" in val:
                    col_map["sebi_tier"] = c_idx
            break

    if header_idx is None:
        raise ValueError(f"Header row not found in {xlsx_path.name}")

    records = []
    for row in rows[header_idx + 1 :]:
        if len(row) <= col_map["sebi_tier"]:
            continue
        isin = str(row[col_map["isin"]] or "").strip()
        if not re.match(r"^IN[EF][A-Z0-9]{9}$", isin):
            continue
        records.append(
            {
                "period_end_date": period_end,
                "isin": isin,
                "company_name": str(row[col_map["company_name"]] or "").strip(),
                "nse_symbol": str(row[col_map["nse_symbol"]] or "").strip(),
                "bse_symbol": str(row[col_map["bse_symbol"]] or "").strip(),
                "avg_mcap_cr": to_float(row[col_map["avg_mcap_cr"]]),
                "sebi_tier": str(row[col_map["sebi_tier"]] or "").strip(),
            }
        )
    return pd.DataFrame(records)


def parse_amfi_ter_excel(xlsx_path: Path) -> pd.DataFrame:
    """Parse one AMFI monthly TER Excel file and aggregate to monthly scheme TER."""
    with xlsx_path.open("rb") as fh:
        wb = openpyxl.load_workbook(fh, read_only=True, data_only=True)
        rows = list(wb[wb.sheetnames[0]].iter_rows(values_only=True))
        wb.close()

    header_idx = None
    col_map: dict[str, int] = {}
    for idx, row in enumerate(rows[:5]):
        cells = [str(c).strip() if c is not None else "" for c in row]
        if "Scheme Name" in cells and "TER Date" in cells:
            header_idx = idx
            for c_idx, val in enumerate(cells):
                if val == "NSDL Scheme Code":
                    col_map["nsdl_code"] = c_idx
                elif val == "Scheme Name":
                    col_map["scheme_name"] = c_idx
                elif val == "Scheme Category":
                    col_map["scheme_category"] = c_idx
                elif val == "TER Date":
                    col_map["ter_date"] = c_idx
                elif "Regular Plan - Total TER" in val:
                    col_map["regular_ter_pct"] = c_idx
                elif "Direct Plan - Total TER" in val:
                    col_map["direct_ter_pct"] = c_idx
            break

    if header_idx is None or "direct_ter_pct" not in col_map:
        return pd.DataFrame()

    records = []
    for row in rows[header_idx + 1 :]:
        if len(row) <= col_map["direct_ter_pct"]:
            continue
        sname = str(row[col_map["scheme_name"]] or "").strip()
        raw_dt = row[col_map["ter_date"]]
        if not sname or raw_dt is None:
            continue
        dt_str = pd.to_datetime(raw_dt).strftime("%Y-%m")
        records.append(
            {
                "nsdl_code": str(row[col_map["nsdl_code"]] or "").strip(),
                "scheme_name": sname,
                "scheme_category": str(row[col_map["scheme_category"]] or "").strip(),
                "ter_month": dt_str,
                "regular_ter_pct": to_float(row[col_map["regular_ter_pct"]]),
                "direct_ter_pct": to_float(row[col_map["direct_ter_pct"]]),
            }
        )

    df = pd.DataFrame(records)
    if df.empty:
        return df
    return (
        df.groupby(["nsdl_code", "scheme_name", "scheme_category", "ter_month"], as_index=False)
        .agg({"regular_ter_pct": "mean", "direct_ter_pct": "mean"})
    )