from __future__ import annotations

import re
import zipfile
from datetime import datetime
from pathlib import Path

import openpyxl
import pandas as pd
import xlrd
from openpyxl.utils.exceptions import InvalidFileException

ISIN_RE = re.compile(r"^IN[EF][A-Z0-9]{9}$")

# Active equity + benchmark index/ETF sheet codes in Nippon consolidated workbooks
NIPPON_TARGET_SHEETS: dict[str, str] = {
    "EA": "Nippon India Large Cap Fund",
    "GF": "Nippon India Growth Mid Cap Fund",
    "SC": "Nippon India Small Cap Fund",
    "EO": "Nippon India Multi Cap Fund",
    "LC": "Nippon India Flexi Cap Fund",
    "LE": "Nippon India Focused Fund",
    "TS": "Nippon India ELSS Tax Saver Fund",
    "GS": "Nippon India Vision Large & Mid Cap Fund",
    "CE": "Nippon India ETF Nifty 100",
    "NP": "Nippon India Nifty Midcap 150 Index Fund",
    "NM": "Nippon India ETF Nifty Midcap 150",
    "NS": "Nippon India Nifty Smallcap 250 Index Fund",
    "NF": "Nippon India Index Fund - Nifty 50 Plan",
}


def _to_float(val: object) -> float:
    if val is None:
        return 0.0
    if isinstance(val, (int, float)):
        return float(val)
    s = str(val).strip().replace(",", "").lstrip("$")
    if s in {"", "@", "-", "--", "NIL", "Nil", "*", "NA"}:
        return 0.0
    if s.endswith("%"):
        return float(s[:-1])
    return float(s)


def _parse_date_from_rows(rows: list[tuple], filename: str) -> str:
    for row in rows[:5]:
        text = " ".join(str(c) for c in row if c is not None)
        m = re.search(r"([A-Za-z]+\s+\d{1,2}\s*,\s*\d{4})", text)
        if m:
            cleaned = re.sub(r"\s+", " ", m.group(1).replace(",", ", "))
            for fmt in ("%B %d, %Y", "%b %d, %Y"):
                try:
                    return datetime.strptime(cleaned.replace(" ,", ","), fmt).strftime("%Y-%m-%d")
                except ValueError:
                    pass
        m2 = re.search(r"(\d{1,2}-[A-Za-z]{3}-\d{4})", text)
        if m2:
            return datetime.strptime(m2.group(1), "%d-%b-%Y").strftime("%Y-%m-%d")
    raise ValueError(f"Could not parse as_of_date from {filename}")


def _read_workbook_sheets(file_path: Path, target_codes: set[str]) -> dict[str, list[tuple]]:
    """Read target sheets using openpyxl first, falling back to xlrd for legacy .xls."""
    sheets: dict[str, list[tuple]] = {}
    try:
        with file_path.open("rb") as fh:
            wb = openpyxl.load_workbook(fh, read_only=True, data_only=True)
            for name in wb.sheetnames:
                if name in target_codes:
                    sheets[name] = list(wb[name].iter_rows(values_only=True))
            wb.close()
        return sheets
    # except Exception:
    except (zipfile.BadZipFile, InvalidFileException, OSError):
        wb_xls = xlrd.open_workbook(file_path)
        for name in wb_xls.sheet_names():
            if name in target_codes:
                ws = wb_xls.sheet_by_name(name)
                sheets[name] = [tuple(ws.row_values(r)) for r in range(ws.nrows)]
        return sheets


def parse_nippon_workbook(file_path: Path) -> tuple[pd.DataFrame, list[dict]]:
    """Parse all target equity & benchmark sheets from one Nippon monthly workbook."""
    sheets = _read_workbook_sheets(file_path, set(NIPPON_TARGET_SHEETS.keys()))
    all_records: list[dict] = []
    metas: list[dict] = []

    for sheet_code, default_name in sheets.items():
        rows = default_name
        if not rows:
            continue

        as_of_date = _parse_date_from_rows(rows, file_path.name)
        header_idx = None
        col_map: dict[str, int] = {}

        for idx, row in enumerate(rows[:15]):
            cells = [str(c).strip() if c is not None else "" for c in row]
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
                    elif "% to NAV" in val:
                        col_map["weight_pct"] = c_idx
                break

        if header_idx is None:
            continue

        scheme_records: list[dict] = []
        benchmark_name = None
        for row in rows[header_idx + 1 :]:
            row_text = " ".join(str(c) for c in row if c is not None)
            if "BENCHMARK NAME" in row_text.upper():
                benchmark_name = row_text.split("-", 1)[-1].strip()

            isin_val = str(row[col_map["isin"]] or "").strip() if len(row) > col_map["isin"] else ""
            if not ISIN_RE.match(isin_val):
                continue

            scheme_records.append(
                {
                    "amc": "Nippon",
                    "sheet_code": sheet_code,
                    "scheme_name": NIPPON_TARGET_SHEETS[sheet_code],
                    "as_of_date": as_of_date,
                    "isin": isin_val,
                    "instrument_name": str(row[col_map["name"]] or "").strip(),
                    "industry": str(row[col_map["industry"]] or "").strip(),
                    "quantity": _to_float(row[col_map["quantity"]]),
                    "market_value_lacs": _to_float(row[col_map["market_value_lacs"]]),
                    "weight_pct": _to_float(row[col_map["weight_pct"]]),
                    "source_file": file_path.name,
                }
            )

        # Normalize decimal fractions (0.0931 -> 9.31%)
        raw_sum = sum(r["weight_pct"] for r in scheme_records)
        if 0 < raw_sum <= 1.5:
            for r in scheme_records:
                r["weight_pct"] = round(r["weight_pct"] * 100.0, 6)

        all_records.extend(scheme_records)
        metas.append(
            {
                "amc": "Nippon",
                "sheet_code": sheet_code,
                "scheme_name": NIPPON_TARGET_SHEETS[sheet_code],
                "as_of_date": as_of_date,
                "benchmark_name": benchmark_name,
                "equity_weight_pct": round(sum(r["weight_pct"] for r in scheme_records), 4),
                "holdings_count": len(scheme_records),
                "source_file": file_path.name,
            }
        )

    return pd.DataFrame(all_records), metas