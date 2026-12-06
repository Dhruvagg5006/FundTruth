from __future__ import annotations

import re

# Standard 12-character ISO 6166 ISIN (covers Indian INE/INF and foreign US/IE/etc.)
ANY_ISIN_RE = re.compile(r"^[A-Z]{2}[A-Z0-9]{9}\d$")


def to_float(val: object) -> float:
    """Parse numeric cells and AMC footnote markers ('@', '$0.00%', '-', 'NIL') to float."""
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


def classify_isin(isin: str) -> str:
    """Classify an ISIN into Indian equity, REIT/InvIT, MF unit, or foreign equity."""
    if isin.startswith("INF"):
        return "MF_OR_ETF"
    if isin.startswith("INE"):
        if isin[5:7] in {"23", "25"}:
            return "REIT_INVIT"
        return "INDIAN_EQUITY"
    return "FOREIGN_EQUITY"


def normalize_weights_to_pct(records: list[dict], key: str = "weight_pct") -> None:
    """Convert decimal weights (sum ~1.0) into percentages (sum ~100.0) in-place."""
    total = sum(r[key] for r in records)
    if 0 < total <= 1.5:
        for r in records:
            r[key] = round(r[key] * 100.0, 6)