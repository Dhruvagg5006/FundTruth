from __future__ import annotations

import json
from pathlib import Path

import pandas as pd


def build_isin_master(raw_root: Path, staging_clean: Path) -> pd.DataFrame:
    """Build unified ISIN <-> NSE symbol <-> BSE scrip code mapping."""
    rows: list[pd.DataFrame] = []

    # 1. From NSE UDiFF ISIN map
    for fp in sorted((raw_root / "nse_bhavcopy" / "udiff_isin_map").glob("*.csv")):
        df = pd.read_csv(fp, usecols=["ISIN", "TckrSymb", "SctySrs", "FinInstrmNm"], dtype=str)
        df = df[df["SctySrs"].isin(["EQ", "BE", "BZ", "SM", "ST"])].copy()
        df = df.rename(
            columns={"ISIN": "isin", "TckrSymb": "nse_symbol", "FinInstrmNm": "security_name"}
        )
        rows.append(df[["isin", "nse_symbol", "security_name"]])

    # 2. From AMFI half-yearly MCap table
    mcap_pq = staging_clean / "amfi_mcap_tiers.parquet"
    if mcap_pq.exists():
        mdf = pd.read_parquet(mcap_pq)[["isin", "nse_symbol", "bse_symbol", "company_name"]].rename(
            columns={"company_name": "security_name"}
        )
        rows.append(mdf)

    # 3. From latest BSE UDiFF Bhavcopy (captures BSE scrip codes + BSE-only equities)
    bse_files = sorted((raw_root / "bse_bhavcopy").glob("*.CSV"))
    if bse_files:
        bdf = pd.read_csv(
            bse_files[-1],
            usecols=["ISIN", "FinInstrmId", "TckrSymb", "FinInstrmNm"],
            dtype=str,
        ).rename(
            columns={
                "ISIN": "isin",
                "FinInstrmId": "bse_scrip_code",
                "TckrSymb": "bse_symbol",
                "FinInstrmNm": "security_name",
            }
        )
        rows.append(bdf)

    combined = pd.concat(rows, ignore_index=True)
    combined["isin"] = combined["isin"].astype(str).str.strip()
    combined = combined[combined["isin"].str.match(r"^INE[A-Z0-9]{9}$", na=False)]

    # Aggregate latest non-empty symbols per ISIN
    def _first_valid(series: pd.Series) -> str:
        for val in reversed(series.tolist()):
            s = str(val or "").strip()
            if s and s not in {"nan", "None", "-"}:
                return s
        return ""

    return combined.groupby("isin", as_index=False).agg(
        {
            "nse_symbol": _first_valid,
            "bse_symbol": _first_valid,
            "bse_scrip_code": _first_valid,
            "security_name": _first_valid,
        }
    )


def parse_nse_bhavcopy_file(csv_path: Path, sym_to_isin: dict[str, str]) -> pd.DataFrame:
    """Parse one NSE sec_bhavdata_full CSV (stripping leading spaces) for known ISINs."""
    df = pd.read_csv(csv_path, dtype=str)
    df.columns = [c.strip() for c in df.columns]
    df["SYMBOL"] = df["SYMBOL"].str.strip()
    df["SERIES"] = df["SERIES"].str.strip()
    df = df[df["SERIES"].isin(["EQ", "BE", "BZ", "SM", "ST"])].copy()
    df["isin"] = df["SYMBOL"].map(sym_to_isin)
    df = df.dropna(subset=["isin"]).copy()
    if df.empty:
        return pd.DataFrame()

    df["trade_date"] = pd.to_datetime(df["DATE1"].str.strip(), format="%d-%b-%Y").dt.strftime(
        "%Y-%m-%d"
    )
    for col in ["OPEN_PRICE", "HIGH_PRICE", "LOW_PRICE", "CLOSE_PRICE", "TTL_TRD_QNTY", "TURNOVER_LACS", "NO_OF_TRADES"]:
        df[col] = pd.to_numeric(df[col].str.strip(), errors="coerce")

    out = pd.DataFrame(
        {
            "isin": df["isin"],
            "trade_date": df["trade_date"],
            "exchange": "NSE",
            "open_price": df["OPEN_PRICE"],
            "high_price": df["HIGH_PRICE"],
            "low_price": df["LOW_PRICE"],
            "close_price": df["CLOSE_PRICE"],
            "volume": df["TTL_TRD_QNTY"],
            "turnover_inr": df["TURNOVER_LACS"] * 100_000.0,
            "num_trades": df["NO_OF_TRADES"],
        }
    )
    return out.dropna(subset=["close_price"]).query("close_price > 0")


def parse_bse_bhavcopy_file(csv_path: Path, target_isins: set[str]) -> pd.DataFrame:
    """Parse one BSE UDiFF Bhavcopy CSV filtered to target ISINs."""
    usecols = [
        "TradDt",
        "ISIN",
        "OpnPric",
        "HghPric",
        "LwPric",
        "ClsPric",
        "TtlTradgVol",
        "TtlTrfVal",
        "TtlNbOfTxsExctd",
    ]
    df = pd.read_csv(csv_path, usecols=usecols, dtype=str)
    df["ISIN"] = df["ISIN"].str.strip()
    df = df[df["ISIN"].isin(target_isins)].copy()
    if df.empty:
        return pd.DataFrame()

    for col in ["OpnPric", "HghPric", "LwPric", "ClsPric", "TtlTradgVol", "TtlTrfVal", "TtlNbOfTxsExctd"]:
        df[col] = pd.to_numeric(df[col], errors="coerce")

    out = pd.DataFrame(
        {
            "isin": df["ISIN"],
            "trade_date": df["TradDt"].str.strip(),
            "exchange": "BSE",
            "open_price": df["OpnPric"],
            "high_price": df["HghPric"],
            "low_price": df["LwPric"],
            "close_price": df["ClsPric"],
            "volume": df["TtlTradgVol"],
            "turnover_inr": df["TtlTrfVal"],
            "num_trades": df["TtlNbOfTxsExctd"],
        }
    )
    return out.dropna(subset=["close_price"]).query("close_price > 0")


def parse_yahoo_equity_json(json_path: Path, isin: str) -> pd.DataFrame:
    """Parse one Yahoo Finance .NS chart JSON into daily OHLCV rows."""
    payload = json.loads(json_path.read_text(encoding="utf-8"))
    results = payload.get("chart", {}).get("result") or []
    if not results:
        return pd.DataFrame()
    res = results[0]
    ts = res.get("timestamp") or []
    quote = (res.get("indicators", {}).get("quote") or [{}])[0]
    if not ts:
        return pd.DataFrame()

    df = pd.DataFrame(
        {
            "isin": isin,
            "trade_date": pd.to_datetime(ts, unit="s", utc=True).strftime("%Y-%m-%d"),
            "exchange": "YF",
            "open_price": quote.get("open"),
            "high_price": quote.get("high"),
            "low_price": quote.get("low"),
            "close_price": quote.get("close"),
            "volume": quote.get("volume"),
            "turnover_inr": None,
            "num_trades": None,
        }
    )
    df = df.dropna(subset=["close_price"]).query("close_price > 0").copy()
    df["turnover_inr"] = df["close_price"] * df["volume"].fillna(0.0)
    return df.drop_duplicates(subset=["isin", "trade_date"])


def parse_bse_index_history_json(json_path: Path, index_name: str) -> pd.DataFrame:
    """Parse bseindices AsiaIndicesGraphData JSON (contains '#@#' delimiter)."""
    raw = json.loads(json_path.read_text(encoding="utf-8"))
    text_part = raw.split("#@#")[1] if isinstance(raw, str) and "#@#" in raw else raw
    arr = json.loads(text_part) if isinstance(text_part, str) else text_part
    df = pd.DataFrame(arr)
    if df.empty:
        return pd.DataFrame()
    df["trade_date"] = pd.to_datetime(df["date"].str.replace(" 00:00:00", "", regex=False)).dt.strftime(
        "%Y-%m-%d"
    )
    df["close_value"] = pd.to_numeric(df["value"], errors="coerce")
    df["index_name"] = index_name
    df["source"] = "BSE_INDICES"
    df = df.dropna(subset=["close_value"]).sort_values("trade_date").drop_duplicates(subset=["trade_date"])
    df["daily_return"] = df["close_value"].pct_change()
    return df[["index_name", "trade_date", "close_value", "daily_return", "source"]]