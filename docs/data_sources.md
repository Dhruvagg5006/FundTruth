# Verified Data Sources & Discovery Gate Inventory

> **Status:** Local raw data collection verified (`1,999` files, `602.36 MB` under `data/raw/`).  
> Every count, date range, and format quirk below was directly observed in the collected files.

---

## 1. Collected Local Inventory (`data/raw/`)

| Dataset | Local Path | Files | Size | Coverage & Verified Contents |
| :--- | :--- | :---: | :---: | :--- |
| **HDFC Monthly Portfolios** | `data/raw/amc_portfolios/hdfc/` | `61` | `10.79 MB` | `Nov 2025 – Oct 2026` (`12` mo × `5` core equity schemes + `Dec 2025` Value Fund). `44–88` ISINs/file; 5 Flexi Cap files have `DerivativeHDFCEQ` sheet. |
| **Nippon India Monthly Portfolios** | `data/raw/amc_portfolios/nippon/` | `34` | `44.65 MB` | Consolidated workbooks (`109` sheets/file, `Jan 2024 – Oct 2026`). Covers all `7` equity categories (`EA`, `GF`, `SC`, `EO`, `LC`, `LE`, `TS`, `GS`) + index funds/ETFs (`CE`, `NM`, `NP`, `NS`, `NF`, `NB`). |
| **PPFAS Monthly Portfolios** | `data/raw/amc_portfolios/ppfas/` | `68` | `8.73 MB` | `2024–2026` monthly disclosures for Parag Parikh Flexi Cap (`PPFCF`) & ELSS Tax Saver (`PPTSF`). |
| **Motilal Oswal Monthly Portfolios** | `data/raw/amc_portfolios/motilal_oswal/` | `5` | `0.86 MB` | `Oct 2026` active equity funds: Large Cap (`YO47`), Midcap (`YO07`), Flexi Cap (`YO08`), Focused (`YO05`), ELSS (`YO09`). |
| **AMFI Daily NAV Snapshots** | `data/raw/amfi_nav/` | `3` | `3.70 MB` | `NAVAll.txt` (`14,492` schemes up to `04-Dec-2026`) + 1-day snapshots (`01-Jun-2026`, `01-Sep-2026`). |
| **AMFI Historical Daily NAVs** | `data/raw/amfi_nav_history/` | `35` | `4.30 MB` | `api.mfapi.in/mf/{code}` JSON histories (`890–5,088` days/scheme up to `03-Dec-2026`) for all active HDFC, Nippon, PPFAS, Motilal Oswal schemes + benchmark index funds. |
| **AMFI Half-Yearly Market Cap** | `data/raw/amfi_mcap/` | `5` | `2.88 MB` | Official semi-annual Excel files (`30Jun2024`, `31Dec2024`, `30Jun2025`, `31Dec2025`, `30Jun2026`) with SEBI Large/Mid/Small Cap categorization. |
| **AMFI Scheme TER Disclosures** | `data/raw/amfi_ter/` | `76` | `14.14 MB` | Daily scheme TER Excel exports: HDFC (`33` mo, `04-2024–12-2026`), Nippon (`26` mo), Motilal (`8` snapshots), PPFAS (`9` snapshots). |
| **NSE Equity Bhavcopy** | `data/raw/nse_bhavcopy/` | `282` | `81.54 MB` | `sec_bhavdata_full_DDMMYYYY.csv` (`2023-12-01` to `2025-01-03`): prices, volume, turnover (Rs. lacs), trades, delivery %. |
| **NSE UDiFF ISIN Map** | `data/raw/nse_bhavcopy/udiff_isin_map/` | `19` | `10.54 MB` | Month-end `BhavCopy_NSE_CM_0_0_0_YYYYMMDD_F_0000.csv` (`Jun 2025 – Dec 2026`) mapping `ISIN <-> TckrSymb`. |
| **NSE Daily Market Cap** | `data/raw/nse_mcap/` | `19` | `8.01 MB` | Month-end `mcapDDMMYYYY.csv` extracted from `PRddmmyy.zip` (`Jun 2025 – Dec 2026`). |
| **BSE UDiFF Equity Bhavcopy** | `data/raw/bse_bhavcopy/` | `475` | `369.34 MB` | Daily `BhavCopy_BSE_CM_0_0_0_YYYYMMDD_F_0000.CSV` (`2025-01-01` to `2026-12-04`) keyed by `ISIN` with OHLC, volume, turnover (`TtlTrfVal`), and trade counts. |
| **Yahoo Finance Stock & Index OHLCV** | `data/raw/yahoo_finance/` | `635` | `38.45 MB` | 3-year daily JSONs (`2023-12-01` to `2026-12-04`) for multi-AMC equity symbols, Nifty 500 constituents, and index proxies (`IDX_CRSLDX`, `IDX_CNX100`, `IDX_NSMIDCP`, `IDX_NSEI`, `HDFCSML250.NS`). |
| **Benchmarks & Constituents** | `data/raw/benchmarks/` | `23` | `1.53 MB` | Nifty constituent CSVs (`500`, `100`, `Midcap 150`, `Smallcap 250`, `50`), BSE `250 SmallCap`/`100`/`500` constituents & 3-yr index histories (`bseindices.com`), Motilal Oswal index components (`NT`, `MI`, `SI`, `NF`) & Oct 2026 index fund `.xlsx` (`YO16`, `YO17`, `YO18`, `YO38`, `YO83`). |
| **NSE Daily Index Closes** | `data/raw/benchmarks/nse_indices_daily/` | `259` | `2.90 MB` | `ind_close_all_DDMMYYYY.csv` (`2023-12-01` to `2024-12-31`). |

### Regulatory Reference Documents (`docs/references/`)
* `1602580413614.pdf`: SEBI Circular `SEBI/HO/IMD/DF3/CIR/P/2020/197` (Oct 5, 2020) — Product Labeling & Risk-o-meter Annexure A.
* `1774024028162.pdf`: SEBI Master Circular for Mutual Funds `HO/24/13/11(1)2026-IMD-POD-1/I/7602/2026` (Mar 20, 2026, effective Apr 1, 2026; Equity Risk-o-meter rules on page 432).

---

## 2. Format Quirks & Data Engineering Findings (Step 6 Gate)

1. **HDFC Riskometer Labels Are Embedded JPEG Images:**
   * Rows `Scheme Riskometer:` and `Benchmark Riskometer:` have empty adjacent cells. The actual risk level is inside two anchored JPEG images (`xl/media/image1.jpeg` and `image2.jpeg`). Across all 64 inspected HDFC files, every image matched one of two exact SHA-256 hashes (`b6ffdbe2962a` = scheme very high; `f3f8053b5842` = benchmark very high).
   * *Adapter design:* Compute SHA-256 hash of embedded `xl/media/*` images against a verified label dictionary, with OCR/manual quarantine fallback if an unseen hash appears.
2. **Nippon Extension vs. Format & Weight Scale Mismatch:**
   * Nippon URLs end in `.xls`, but the files are OOXML `.xlsx` archives (`xlrd` fails; `openpyxl` succeeds).
   * `% to NAV` is stored as a decimal fraction (`0.0931` = `9.31%`), unlike HDFC's percentage convention (`9.13`). Adapter must normalize dynamically based on portfolio sum (`~1.0` vs. `~100.0`).
3. **Scheme Renames Over Time:**
   * `HDFC ELSS Tax saver` (`Nov 2025 – Jul 2026`) was renamed `HDFC ELSS - Tax Saver Fund` (`Aug – Oct 2026`). `dim_scheme` tracks this via `amfi_scheme_code` (`119060`) and SCD Type 2 effective dates.
4. **NSE Archive Throttling & Dual-Exchange Continuity:**
   * `nsearchives.nseindia.com` returned `403` after heavy concurrent requests (`>500`), leaving NSE bhavcopy covering `2023-12-01 – 2025-01-03`. Combining **NSE (`2023-12 – 2025-01`) + BSE UDiFF (`2025-01 – 2026-12`) + Yahoo Finance (`2023-12 – 2026-12`)** yields zero calendar gaps and satisfies SEBI's dual-exchange conservatism check.
5. **AMFI TER Rate Limiting (`429`):**
   * Rapid sequential calls to `amfiindia.com/api/populate-te-rdata-revised` return HTTP `429`. Adapters must pace requests (`>= 1.5s` delay + exponential backoff).
6. **Foreign Equity & REIT/InvIT ISINs:**
   * `INE041025011`, `INE0NDH25011`, `INE0GGX23010` are InvIT/REIT units (`23`/`25` ISIN series), and PPFAS holds `US*` foreign equities. These follow dedicated SEBI Annexure A asset-class rules (`REITs/InvITs = 7`, `Foreign Securities = 7`) rather than Indian equity bhavcopy lookup.

---

## 3. Known Gaps & Documented Fallbacks

| Gap | Impact | Documented Fallback |
| :--- | :--- | :--- |
| **Impact Cost (all stocks)** | Required by SEBI Equity Table 6 | No free historical per-stock impact-cost feed exists. Use turnover/volume liquidity proxy from NSE `TURNOVER_LACS` & BSE `TtlTrfVal`, explicitly marked approximate in `methodology.md` and UI. |
| **BSE 250 SmallCap Weights** | Benchmark for HDFC Small Cap | We have BSE 250 SmallCap constituents & 3-yr index levels, plus 34 months of Nippon Nifty Smallcap 250 Index Fund weights. Monthly BSE 250 SmallCap weights can be cap-approximated via `nse_mcap` + BSE constituents, or cross-checked against Nifty Smallcap 250. |
| **PPFAS Missing TER Months** | Audit C fee comparison (`11-2024 – 08-2026`) | Retry with `>= 2s` backoff; TER shifts slowly, so nearest valid month or AMC factsheet value can be used with a staleness flag. |
