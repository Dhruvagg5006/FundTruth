# FundTruth — Plain-English Guide to What We Built, Your Datasets & Results So Far

This document explains—in simple, everyday language—**everything we have done up to Step 7B**, **what each raw and cleaned file actually contains**, and **how to interpret the results we have measured so far**.

---

## 1. What We Have Done So Far (Big Picture)

Think of FundTruth like a **factory pipeline**:

1. **Collected the raw ingredients (`data/raw/` — 1,999 files, 602 MB):**
   We gathered public mutual fund holdings, daily fund prices (NAVs), daily stock prices, company size lists, expense ratios (TER), and stock market index benchmarks from 4 mutual fund houses and Indian market websites.
2. **Cleaned up duplicates & set up the workspace:**
   We unpacked your original zip, removed 5 duplicate/redundant files, organized everything into `data/raw/` and `docs/`, initialized Git + `uv` (Python 3.12), created `.gitignore` (so raw files never bloat GitHub), and pushed the code to your `fundtruth` GitHub repo.
3. **Built 4 custom "readers" (Adapters) + Quality Guardrails (`src/fundtruth/`):**
   Every mutual fund company formats its Excel files differently. We wrote Python readers for **HDFC, Nippon India, PPFAS, and Motilal Oswal**, plus **AMFI** and **NSE/BSE/Yahoo Finance** market data—and protected them with **7 automated unit tests** (`pytest`) and a **Pandera quality gate** that catches broken data before it enters the database.
4. **Converted messy raw files into clean, fast analytics tables (`data/staging/clean/`):**
   All raw spreadsheets, JSONs, and CSVs are now converted into clean `.parquet` tables—ready to be loaded into PostgreSQL in Step 8.

---

## 2. Plain-English Guide to Every Dataset (`data/raw/`)

Imagine you want to check whether a mutual fund is telling the truth about its risk and fees. Here is **why each folder exists** and **what is inside**:

### A. What the Fund Owns (`data/raw/amc_portfolios/`)
Every month, mutual fund companies (AMCs) publish an Excel sheet listing every single stock they held on the last day of the month, how many shares they held, and what `%` of the fund's money is in each stock.

| Folder | Files | What's Inside (Simple Words) | Why We Need It |
| :--- | :---: | :--- | :--- |
| `hdfc/` | `61` | 12 months (`Nov 2025 – Oct 2026`) for 5 HDFC equity funds (Large, Mid, Small, Flexi, ELSS) + Dec 2025 Value Fund. | Tells us exact stocks & weights HDFC held each month + HDFC's Riskometer dial image. |
| `nippon/` | `34` | 34 monthly consolidated workbooks (`Jan 2024 – Oct 2026`). Each file has ~109 sheets covering all 7 equity categories + Nippon's own Nifty index funds/ETFs. | Gives us **multi-year depth (nearly 3 years)** across all 7 categories + monthly benchmark index weights. |
| `ppfas/` | `68` | `2024–2026` monthly Excel files for Parag Parikh Flexi Cap (`PPFCF`) and Parag Parikh ELSS Tax Saver (`PPTSF`). | Adds a popular flexi-cap/ELSS fund that also owns **US tech stocks** (foreign securities). |
| `motilal_oswal/` | `5` | `Oct 2026` monthly Excel files for Motilal Oswal Large Cap, Midcap, Flexi Cap, Focused, and ELSS funds. | Adds a 4th fund house across categories for cross-AMC comparison. |

> **What is an ISIN?**  
> Every stock has a unique 12-character ID called an **ISIN** (like an Aadhaar number for shares):
> * `INE...` = Indian company equity (e.g., `INE040A01034` is HDFC Bank).
> * `INE...23...` or `INE...25...` = REITs / InvITs (real estate / infrastructure trusts).
> * `INF...` = Mutual Fund or ETF units.
> * `US...` = Foreign stocks (like Alphabet or Microsoft held by Parag Parikh Flexi Cap).
> Using ISINs lets us join files even when one Excel calls a company `"HDFC Bank Ltd."` and another calls it `"HDFC BANK LIMITED"`.

---

### B. Fund Prices & Fees (`data/raw/amfi_*`)

| Folder | Files | What's Inside (Simple Words) | Why We Need It |
| :--- | :---: | :--- | :--- |
| `amfi_nav/` | `3` | `NAVAll.txt` (`14,492` mutual fund schemes on Dec 4, 2026) + 2 single-day snapshots. | Master directory of AMFI **Scheme Codes** (the official ID number for each mutual fund plan). |
| `amfi_nav_history/` | `35` | Daily historical **NAV** (price of 1 unit of a mutual fund) from `mfapi.in`, going back 3–20 years for our active funds & benchmark index funds. | Needed for **Audit B** (how much the fund's price actually bounced up and down) and **Audit C** (Tracking Error vs. benchmark). |
| `amfi_mcap/` | `5` | Official AMFI **Half-Yearly Market-Cap list** (`Jun 2024` – `Jun 2026`). Ranks Indian companies and labels each one **Large Cap** (top 100), **Mid Cap** (101–250), or **Small Cap** (251+). | **Audit A (SEBI Riskometer formula)** requires this exact list to score each stock: Large Cap = `5`, Mid Cap = `7`, Small Cap = `9`. |
| `amfi_ter/` | `76` | Official AMFI **Total Expense Ratio (TER)** Excel files (`2024–2026`). Shows the yearly `%` fee charged for Regular Plan vs. Direct Plan. | **Audit C** compares this fee against how active the fund really is. *(For example, in Oct 2026 HDFC Flexi Cap charged `0.75%` Direct vs `1.35%` Regular.)* |

---

### C. Individual Stock Prices & Trading Volume (`nse_*`, `bse_*`, `yahoo_finance/`)
To reconstruct SEBI's official Riskometer score (**Audit A**), we don't just look at the fund's NAV—SEBI's formula requires **2 years of daily prices and liquidity for every individual stock inside the fund**.

| Folder | Files | What's Inside (Simple Words) | Why We Need It |
| :--- | :---: | :--- | :--- |
| `nse_bhavcopy/` | `282` | Daily end-of-day stock prices, shares traded, and rupee turnover from NSE (`Dec 2023 – Jan 2025`). | Gives 2024 daily prices & volume/turnover (until NSE throttled bulk downloads). |
| `nse_bhavcopy/udiff_isin_map/` | `19` | Month-end NSE UDiFF files (`Jun 2025 – Dec 2026`) linking `ISIN ↔ NSE Symbol`. | Connects NSE stock symbols (like `HDFCBANK`) to their 12-digit ISINs. |
| `nse_mcap/` | `19` | Month-end market value (`Market Cap`) of every NSE stock (`Jun 2025 – Dec 2026`). | Used to classify newly listed IPOs and approximate market-cap benchmark weights. |
| `bse_bhavcopy/` | `475` | Daily end-of-day stock prices, volume, and rupee turnover from BSE (`Jan 2025 – Dec 2026`), **already tagged with ISIN**. | Fills the entire `2025–2026` window cleanly and gives **dual-exchange** prices + turnover for our liquidity proxy. |
| `yahoo_finance/` | `635` | 3-year daily `.NS` stock & index price histories (`Dec 2023 – Dec 2026`). | Backup & cross-check for daily stock volatility across the full 3-year window. |

---

### D. Benchmarks (`data/raw/benchmarks/`)
To check if an active fund is secretly copying an index (**Audit C: Closet Indexing**), we need to know what stocks are in the benchmark index and how the index performed.

| Folder / Files | Files | What's Inside (Simple Words) | Why We Need It |
| :--- | :---: | :--- | :--- |
| `benchmarks/` | `23` | Official constituent stock lists for Nifty 50/100/500/Midcap 150/Smallcap 250 + **BSE 250 SmallCap / BSE 100 / BSE 500** constituents and 3-yr histories (`bseindices.com`) + Motilal Oswal index fund weights. | Gives exact benchmark membership and daily index returns (including BSE 250 SmallCap for HDFC Small Cap Fund). |
| `benchmarks/nse_indices_daily/` | `259` | Daily NSE index closes (`Dec 2023 – Dec 2024`). | Historical NSE index levels. |

---

## 3. Clean Tables We Created (`data/staging/clean/`) & What the Numbers Mean

When we ran our 3 ingestion pipelines, Python read all those raw files, cleaned them, checked them, and produced **7 clean `.parquet` files**:

| Parquet File (`data/staging/clean/`) | Measured Size / Count | What It Represents & How to Interpret It |
| :--- | :--- | :--- |
| `holdings_monthly.parquet` | **`59,912` rows** across **`576` scheme-months**, **`26` schemes**, **`1,164` ISINs** | Every stock held by our 26 active & index funds each month from `2024–2026`. `576` scheme-months gives us real cross-fund and multi-year history! |
| `portfolio_meta.parquet` | **`1` row per parsed scheme-month** | Stores scheme-level metadata: benchmark name, decoded Riskometer label, cash `%`, and holding count. |
| `nav_daily.parquet` | **`103,244` rows** across **`35` schemes** | Daily fund prices + `daily_return` (`%` change day-over-day) for our active funds & benchmark index funds. |
| `amfi_mcap_tiers.parquet` | **`26,103` rows** across **`5` half-year periods** | Official SEBI Large / Mid / Small Cap tag for every Indian stock from Jun 2024 to Jun 2026. |
| `ter_monthly.parquet` | **`7,211` rows** across **`33` months** | Monthly Regular vs. Direct expense ratios (`%` fee) across schemes. |
| `isin_master.parquet` | **`7,092` ISINs** | Master lookup dictionary mapping each ISIN to its NSE symbol, BSE scrip code, and company name. |
| `stock_prices_daily.parquet` | **`992,031` rows** across **`886` portfolio/benchmark ISINs** | Almost **1 million** daily price & turnover rows stitched across NSE (`2023–2024`), BSE (`2025–2026`), and Yahoo Finance (`2023–2026`). *(This confirmed our blueprint estimate of ~1M rows per big table!)* |
| `benchmark_prices_daily.parquet` | **`5,198` rows** | Daily closing values & returns for Nifty 50, Nifty 100, Nifty Midcap, Nifty 500, BSE 100, BSE 500, and BSE 250 SmallCap. |

---

## 4. Real-World Data Bugs We Already Caught & Fixed

These real surprises came straight out of your files—and fixing them is what makes this project real Data Engineering:

1. **HDFC hides Riskometer labels inside JPEG pictures:** The Excel cells next to `Scheme Riskometer:` were empty. We decoded the embedded JPEG image hashes (`b6ffdbe2962a` & `f3f8053b5842`)—all 61 HDFC files decoded to `"Very High"`.
2. **HDFC writes `"@"` and Nippon writes `"$0.00%"` instead of `0`:** Both AMCs use footnote symbols for tiny holdings (`< 0.01%`), which crashed `float()` until we wrote a shared `to_float()` cleaner.
3. **HDFC Flexi Cap held `15.03%` cash in Jan 2026:** Our first test expected equity alone to be `>= 85%`, and failed at `84.44%`—revealing that the fund sat on `15.03%` cash that month (`84.44 + 15.03 = 99.47%`).
4. **Nippon files lie about their extension & scale:** Files end in `.xls` (so `openpyxl` rejected them by filename and `xlrd` rejected them by content!), and `% to NAV` is `0.0931` instead of `9.31`. Opening with `open("rb")` + normalizing `0–1` fractions solved both.
5. **Quarantine gate caught `4,135` broken PPFAS rows (`173%–192%` sums!):** In 2024 `.xls` files, PPFAS put the scheme title in column 1 instead of column 0, leaving `scheme_name` blank and merging `PPFCF` (Flexi Cap) + `PPTSF` (ELSS) together. Fixing the title scan dropped `quarantine_rows` from **`4,135` → `0`**.
6. **NSE CSVs have hidden leading spaces:** Columns like `' SERIES'` and values like `' EQ'` had leading spaces; stripping both unlocked all 2024 NSE rows cleanly.
7. **BSE index JSON uses `"#@#"` separator:** `bseindices.com` packs two payloads separated by `"#@#"` in one JSON string; splitting on `"#@#"` gave all 3 years of BSE 250 SmallCap history.

---

## 5. Where We Are & What Comes Next

* **Completed:** Steps 1–6 (Research, Architecture, Stack, Repo + GitHub, Environment, and **100% of Data Ingestion & Staging Parquet** with **7 passing unit tests**).
* **Next (Step 8 onward):** Load these 7 clean `.parquet` tables into **PostgreSQL**, write SQL & Python for **Audits A, B, and C**, train **Audit D (LightGBM + SHAP)**, build the **FastAPI + React + Power BI** app, and containerize/deploy!
