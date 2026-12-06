from __future__ import annotations

import hashlib
import re
import zipfile
from datetime import datetime
from pathlib import Path

import openpyxl
import pandas as pd

ISIN_RE = re.compile(r"^IN[EF][A-Z0-9]{9}$")

# Verified SHA-256 prefixes for HDFC embedded Riskometer dial JPEGs
RISKOMETER_IMAGE_HASHES: dict[str, str] = {
    "b6ffdbe2962a": "Very High",  # Scheme riskometer
    "f3f8053b5842": "Very High",  # Benchmark riskometer
}


def decode_hdfc_riskometer_images(xlsx_path: Path) -> tuple[str, str]:
    """Decode scheme and benchmark riskometer labels from embedded JPEG hashes."""
    labels: list[str] = []
    with zipfile.ZipFile(xlsx_path, "r") as zf:
        media_files = sorted(n for n in zf.namelist() if n.startswith("xl/media/"))
        for mf in media_files:
            digest = hashlib.sha256(zf.read(mf)).hexdigest()[:12]
            labels.append(RISKOMETER_IMAGE_HASHES.get(digest, f"UNKNOWN:{digest}"))

    scheme_risk = labels[0] if len(labels) >= 1 else "MISSING"
    bench_risk = labels[1] if len(labels) >= 2 else "MISSING"
    return scheme_risk, bench_risk


def _parse_as_of_date(text: str, filename: str) -> str:
    """Extract YYYY-MM-DD as_of_date from sheet subtitle or filename."""
    m = re.search(r"(\d{1,2}-[A-Za-z]{3}-\d{4})", text)
    if m:
        return datetime.strptime(m.group(1), "%d-%b-%Y").strftime("%Y-%m-%d")
    m2 = re.search(r"(\d{1,2}\s+[A-Za-z]+\s+\d{4})", filename)
    if m2:
        return datetime.strptime(m2.group(1), "%d %B %Y").strftime("%Y-%m-%d")
    raise ValueError(f"Could not parse as_of_date from {filename}")

def _to_float(val: object) -> float:
    """Convert numeric or HDFC footnote markers ('@', '-', 'NIL') to float."""
    if val is None:
        return 0.0
    if isinstance(val, (int, float)):
        return float(val)
    s = str(val).strip().replace(",", "")
    if s in {"", "@", "-", "--", "NIL", "Nil", "*"}:
        return 0.0
    return float(s)

def parse_hdfc_portfolio(xlsx_path: Path) -> tuple[pd.DataFrame, dict]:
    """Parse one HDFC monthly portfolio .xlsx into a holdings DataFrame and metadata."""
    wb = openpyxl.load_workbook(xlsx_path, read_only=True, data_only=True)
    ws = wb[wb.sheetnames[0]]

    rows = list(ws.iter_rows(values_only=True))
    wb.close()

    scheme_title = str(rows[0][0] or "").strip()
    scheme_name = scheme_title.split("(")[0].strip()
    subtitle = str(rows[1][0] or "").strip() if len(rows) > 1 else ""
    as_of_date = _parse_as_of_date(subtitle, xlsx_path.name)

    # Locate the table header row dynamically
    header_idx = None
    col_map: dict[str, int] = {}
    for idx, row in enumerate(rows):
        cells = [str(c).strip() if c is not None else "" for c in row]
        if "ISIN" in cells and any("Name Of the Instrument" in c for c in cells):
            header_idx = idx
            for c_idx, val in enumerate(cells):
                if val == "ISIN":
                    col_map["isin"] = c_idx
                elif "Name Of the Instrument" in val:
                    col_map["name"] = c_idx
                elif "Industry" in val:
                    col_map["industry"] = c_idx
                elif val == "Quantity":
                    col_map["quantity"] = c_idx
                elif "Market/ Fair Value" in val:
                    col_map["market_value_lacs"] = c_idx
                elif "% to NAV" in val:
                    col_map["weight_pct"] = c_idx
            break

    if header_idx is None:
        raise ValueError(f"Header row not found in {xlsx_path.name}")

    records: list[dict] = []
    cash_pct = 0.0
    benchmark_name = None

    for row in rows[header_idx + 1 :]:
        row_text = " ".join(str(c) for c in row if c is not None)
        if "Portfolio Benchmark" in row_text:
            bm = re.search(r'"([^"]+)"', row_text)
            if bm:
                benchmark_name = bm.group(1).strip()

        if "Cash, Cash Equivalents and Net Current Assets" in row_text:
            nums = [float(c) for c in row if isinstance(c, (int, float))]
            if nums:
                cash_pct = nums[-1]

        isin_val = str(row[col_map["isin"]] or "").strip()
        if not ISIN_RE.match(isin_val):
            continue

        records.append(
            {
                "amc": "HDFC",
                "scheme_name": scheme_name,
                "as_of_date": as_of_date,
                "isin": isin_val,
                "instrument_name": str(row[col_map["name"]] or "").strip(),
                "industry": str(row[col_map["industry"]] or "").strip(),
                "quantity": _to_float(row[col_map["quantity"]]),
                "market_value_lacs": _to_float(row[col_map["market_value_lacs"]]),
                "weight_pct": _to_float(row[col_map["weight_pct"]]),
                "source_file": xlsx_path.name,
            }
        )

    scheme_risk, bench_risk = decode_hdfc_riskometer_images(xlsx_path)
    df = pd.DataFrame(records)
    metadata = {
        "amc": "HDFC",
        "scheme_name": scheme_name,
        "as_of_date": as_of_date,
        "benchmark_name": benchmark_name,
        "scheme_riskometer": scheme_risk,
        "benchmark_riskometer": bench_risk,
        "equity_weight_pct": round(float(df["weight_pct"].sum()), 4) if not df.empty else 0.0,
        "cash_pct": round(cash_pct, 4),
        "holdings_count": len(df),
        "source_file": xlsx_path.name,
    }
    return df, metadata