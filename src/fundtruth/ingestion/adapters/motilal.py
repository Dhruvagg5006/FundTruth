from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path

import openpyxl
import pandas as pd

from fundtruth.ingestion.adapters.common import (
    ANY_ISIN_RE,
    classify_isin,
    normalize_weights_to_pct,
    to_float,
)


def parse_motilal_portfolio(file_path: Path) -> tuple[pd.DataFrame, dict]:
    """Parse one Motilal Oswal monthly portfolio .xlsx into a DataFrame and metadata."""
    with file_path.open("rb") as fh:
        wb = openpyxl.load_workbook(fh, read_only=True, data_only=True)
        rows = list(wb[wb.sheetnames[0]].iter_rows(values_only=True))
        wb.close()

    as_of_date = None
    scheme_name = ""
    for row in rows[:12]:
        text = " ".join(str(c).strip() for c in row if c is not None).strip()
        m = re.search(r"AS ON\s+([A-Za-z]+\s+\d{1,2}\s*,\s*\d{4})", text, re.IGNORECASE)
        if m:
            cleaned = re.sub(r"\s+", " ", m.group(1)).replace(" ,", ",")
            as_of_date = datetime.strptime(cleaned, "%B %d, %Y").strftime("%Y-%m-%d")
        elif "MOTILAL OSWAL" in text.upper() and "ASSET MANAGEMENT" not in text.upper():
            scheme_name = text.title()

    if not as_of_date:
        raise ValueError(f"Could not parse as_of_date from {file_path.name}")

    header_idx = None
    col_map: dict[str, int] = {}
    for idx, row in enumerate(rows[:20]):
        cells = [re.sub(r"\s+", " ", str(c)).strip() if c is not None else "" for c in row]
        if "ISIN" in cells and any("Name of the Instrument" in c for c in cells):
            header_idx = idx
            for c_idx, val in enumerate(cells):
                if val == "ISIN":
                    col_map["isin"] = c_idx
                elif "Name of the Instrument" in val:
                    col_map["name"] = c_idx
                elif "Industry" in val:
                    col_map["industry"] = c_idx
                elif val == "Quantity":
                    col_map["quantity"] = c_idx
                elif "Market/Fair Value" in val:
                    col_map["market_value_lacs"] = c_idx
                elif "% to Net Assets" in val or "% to NAV" in val:
                    col_map["weight_pct"] = c_idx
            break

    if header_idx is None:
        raise ValueError(f"Header row not found in {file_path.name}")

    records: list[dict] = []
    for row in rows[header_idx + 1 :]:
        if len(row) <= col_map["isin"]:
            continue
        isin_val = str(row[col_map["isin"]] or "").strip()
        if not ANY_ISIN_RE.match(isin_val):
            continue

        records.append(
            {
                "amc": "Motilal Oswal",
                "scheme_name": scheme_name,
                "as_of_date": as_of_date,
                "isin": isin_val,
                "asset_class": classify_isin(isin_val),
                "instrument_name": str(row[col_map["name"]] or "").strip(),
                "industry": str(row[col_map["industry"]] or "").strip(),
                "quantity": to_float(row[col_map["quantity"]]),
                "market_value_lacs": to_float(row[col_map["market_value_lacs"]]),
                "weight_pct": to_float(row[col_map["weight_pct"]]),
                "source_file": file_path.name,
            }
        )

    normalize_weights_to_pct(records)
    df = pd.DataFrame(records)
    meta = {
        "amc": "Motilal Oswal",
        "scheme_name": scheme_name,
        "as_of_date": as_of_date,
        "equity_weight_pct": round(float(df["weight_pct"].sum()), 4) if not df.empty else 0.0,
        "holdings_count": len(df),
        "source_file": file_path.name,
    }
    return df, meta