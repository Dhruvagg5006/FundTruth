from __future__ import annotations

import re
import zipfile
from datetime import datetime
from pathlib import Path

import openpyxl
import pandas as pd
import xlrd
from openpyxl.utils.exceptions import InvalidFileException

from fundtruth.ingestion.adapters.common import (
    ANY_ISIN_RE,
    classify_isin,
    normalize_weights_to_pct,
    to_float,
)


def _read_first_sheet(file_path: Path) -> list[tuple]:
    try:
        with file_path.open("rb") as fh:
            wb = openpyxl.load_workbook(fh, read_only=True, data_only=True)
            rows = list(wb[wb.sheetnames[0]].iter_rows(values_only=True))
            wb.close()
        return rows
    except (zipfile.BadZipFile, InvalidFileException, OSError):
        wb_xls = xlrd.open_workbook(file_path)
        ws = wb_xls.sheet_by_index(0)
        return [tuple(ws.row_values(r)) for r in range(ws.nrows)]


def _parse_ppfas_date(rows: list[tuple], filename: str) -> str:
    for row in rows[:5]:
        text = " ".join(str(c) for c in row if c is not None)
        m = re.search(r"([A-Za-z]+\s+\d{1,2}\s*,\s*\d{4})", text)
        if m:
            cleaned = re.sub(r"\s+", " ", m.group(1)).replace(" ,", ",")
            for fmt in ("%B %d, %Y", "%b %d, %Y"):
                try:
                    return datetime.strptime(cleaned, fmt).strftime("%Y-%m-%d")
                except ValueError:
                    pass
    m2 = re.search(r"([A-Za-z]+_\d{1,2}_\d{4})", filename)
    if m2:
        return datetime.strptime(m2.group(1), "%B_%d_%Y").strftime("%Y-%m-%d")
    raise ValueError(f"Could not parse date from {filename}")


def parse_ppfas_portfolio(file_path: Path) -> tuple[pd.DataFrame, dict]:
    """Parse one PPFAS monthly portfolio (.xls or .xlsx) into a DataFrame and metadata."""
    rows = _read_first_sheet(file_path)
    scheme_title = next(
        (
            str(cell).strip()
            for r in rows[:4]
            for cell in r
            if cell is not None and str(cell).strip()
        ),
        "",
    )
    scheme_name = scheme_title.split("(")[0].strip()
    as_of_date = _parse_ppfas_date(rows, file_path.name)

    header_idx = None
    col_map: dict[str, int] = {}
    for idx, row in enumerate(rows[:15]):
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
                "amc": "PPFAS",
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
        "amc": "PPFAS",
        "scheme_name": scheme_name,
        "as_of_date": as_of_date,
        "equity_weight_pct": round(float(df["weight_pct"].sum()), 4) if not df.empty else 0.0,
        "holdings_count": len(df),
        "source_file": file_path.name,
    }
    return df, meta