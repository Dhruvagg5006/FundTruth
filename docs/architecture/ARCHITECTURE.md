# FundTruth — System & Data Architecture

## 1. End-to-End System Architecture

FundTruth uses a **single-node batch medallion architecture** (`Raw → Staging Parquet → PostgreSQL Core → Audit/ML Marts → FastAPI → React & Power BI`), orchestrated via scheduler-agnostic Python CLI tasks.

```mermaid
flowchart TD
    subgraph Sources["External Public Data Sources"]
        S1["AMC Monthly Disclosures (HDFC, Nippon, PPFAS, Motilal Oswal)"]
        S2["AMFI Feeds (NAVAll, mfapi.in, Half-Yr MCap, TER)"]
        S3["Exchanges & Prices (NSE Bhavcopy, BSE UDiFF, Yahoo Finance)"]
        S4["Benchmarks (NiftyIndices, BSEIndices, Index Fund Portfolios)"]
    end

    subgraph Raw["Raw Layer - data/raw (Immutable)"]
        R1["Original .xlsx / .xls / .csv / .json / .txt / .pdf"]
    end

    subgraph Transform["Transform & Quality Gate"]
        T1["Source-Specific Adapters"]
        T2["ISIN & Entity Resolution (UDiFF + AMFI + RapidFuzz)"]
        T3["Pandera Quality Gates"]
        Q1["Quarantine & Alerts (data/staging/quarantine)"]
        P1["Clean Staging Parquet (data/staging/clean)"]
    end

    subgraph Warehouse["PostgreSQL Core & Marts"]
        W1["Core Normalized Tables (dim_*, fact_*)"]
        W2["Deterministic Audits A, B, C"]
        W3["ML Audit D (LightGBM + Optuna + SHAP + MLflow)"]
        W4["Analytics Marts & SQL Views"]
    end

    subgraph Serving["Serving & Observability"]
        A1["FastAPI (/api/v1 + slowapi)"]
        U1["React + TypeScript + Vite App"]
        B1["Power BI Desktop (.pbix)"]
        M1["Monitoring (Pipeline Health, PSI/KS Drift, CloudWatch)"]
    end

    S1 --> R1
    S2 --> R1
    S3 --> R1
    S4 --> R1

    R1 --> T1 --> T2 --> T3
    T3 -->|Pass| P1 --> W1
    T3 -->|Fail| Q1

    W1 --> W2 --> W4
    W1 --> W3 --> W4
    W4 --> A1 --> U1
    W4 --> B1
    T3 --> M1
    W3 --> M1
```

---

## 2. Pipeline Execution & Quality Flow

Every ingestion and transformation step is exposed as an **idempotent CLI command** (`src/fundtruth/pipelines/`). Re-running a job for the same scheme and date updates or skips safely without creating duplicates.

```mermaid
flowchart LR
    A["Scheduler Trigger (Airflow / Cron / EventBridge)"] --> B["Run Adapter (Save Raw Unchanged)"]
    B --> C["Parse Format & Decode Riskometer"]
    C --> D["Resolve Security Names to ISIN"]
    D --> E{"Pandera Quality Gate"}
    E -->|Pass: Weights ~100%, Valid ISINs, No NAV Spikes| F["Write Staging Parquet"]
    E -->|Fail: Missing ISINs, Bad Sum, Schema Error| G["Write Quarantine + Log Alert"]
    F --> H["Idempotent Upsert to PostgreSQL Core"]
    H --> I["Recompute Audits A, B, C & Features"]
    I --> J["Score Audit D Model & Log PSI/KS Drift"]
```

### Key Quality Gates (Pandera)
1. **Portfolio Holdings Gate:**
   * Equity + debt + cash + derivatives weights sum within `[98.0%, 102.0%]` (after normalizing Nippon decimal fractions `0.0931` vs. HDFC percentages `9.13`).
   * At least `95%` of equity weight resolves to valid 12-character `IN[EF]...` (or foreign) ISINs.
   * No duplicate `(scheme_id, as_of_date, isin, asset_class)` primary keys after aggregation.
2. **NAV & Stock Price Gate:**
   * Strictly positive NAVs / close prices (`> 0`).
   * Daily return anomaly check (`|r_t| > 40%` flagged for corporate action / split verification before loading).
3. **Quarantine Policy:**
   * Bad rows or failed files are written to `data/staging/quarantine/` with failure reason, timestamp, and source filename—never silently dropped or loaded into core tables.

---

## 3. PostgreSQL Warehouse Schema Design

The warehouse separates **slowly changing entity metadata** from **time-series facts** and **precomputed audit marts**.

### Core Dimension Tables
* `dim_scheme` (SCD Type 2 for renames/category/benchmark changes, e.g., `HDFC ELSS Tax saver` → `HDFC ELSS - Tax Saver Fund`):
  * `scheme_sk` (PK), `amfi_scheme_code`, `isin_direct_growth`, `amc_name`, `scheme_name`, `sebi_category`, `benchmark_name`, `effective_from`, `effective_to`, `is_current`
* `dim_security`:
  * `isin` (PK), `security_name`, `nse_symbol`, `bse_scrip_code`, `sector`, `asset_class` (`EQUITY`, `REIT_INVIT`, `FOREIGN_EQUITY`, `DEBT`, `CASH`, `DERIVATIVE`)
* `dim_amfi_mcap_period`:
  * `(half_year_end_date, isin)` (PK), `avg_mcap_cr`, `mcap_rank`, `sebi_tier` (`Large Cap`, `Mid Cap`, `Small Cap`)

### Core Fact Tables
* `fact_holdings_monthly`:
  * `(scheme_sk, as_of_date, isin, asset_class)` (PK), `quantity`, `market_value_lacs`, `weight_pct`, `source_file`
* `fact_nav_daily`:
  * `(amfi_scheme_code, nav_date)` (PK), `nav`, `daily_return`
* `fact_stock_price_daily`:
  * `(isin, trade_date, exchange)` (PK: `NSE`, `BSE`, `YF`), `open_price`, `high_price`, `low_price`, `close_price`, `volume`, `turnover_inr`, `num_trades`, `mcap_inr`
* `fact_ter_monthly`:
  * `(scheme_sk, ter_date)` (PK), `regular_total_ter_pct`, `direct_total_ter_pct`, `direct_ber_pct`
* `fact_riskometer_disclosed`:
  * `(scheme_sk, as_of_date)` (PK), `scheme_risk_level`, `benchmark_risk_level`, `decode_method` (`IMAGE_HASH`, `TEXT`, `PDF`)
* `fact_benchmark_weights`:
  * `(benchmark_name, as_of_date, isin)` (PK), `weight_pct`, `weight_source` (`INDEX_FUND`, `MCAP_APPROX`, `CONSTITUENTS`)

### Precomputed Audit & ML Marts
* `mart_audit_a_riskometer`: Reconstructed Market Cap / Volatility / Liquidity scores, total Risk Value, implied label, disclosed label, `is_match`, `score_margin_to_boundary`.
* `mart_audit_b_dispersion`: Rolling 1y/2y realized annualized volatility, downside volatility, max drawdown, 95% VaR, and within-label category percentile.
* `mart_audit_c_activeness`: Monthly Active Share, rolling 1y Tracking Error, Direct TER, Active Fee Ratio (`TER / Active Share`), and peer-group flag.
* `mart_audit_d_forecast`: Time-split out-of-sample predictions (`LightGBM` vs. `label_baseline` & `trailing_vol_baseline`), SHAP top feature attributions per scheme-month, and PSI/KS drift metrics.

---

## 4. API & Frontend Architecture

### FastAPI Contract (`/api/v1`)
* `GET /api/v1/health` — DB connectivity, latest ingestion timestamps, row counts
* `GET /api/v1/schemes` — Filterable list of schemes (by AMC, SEBI category, disclosed/implied riskometer)
* `GET /api/v1/schemes/{scheme_code}/audit` — Full Audit A–D dossier (time-series of reconstructed vs. disclosed risk, dispersion peers, Active Share vs. TER, forward risk prediction + SHAP drivers)
* `GET /api/v1/leaderboards/gaps` — Ranked schemes by realized volatility dispersion, lowest Active Share for high TER, and lowest Riskometer score margin
* `GET /api/v1/quality/status` — Latest pipeline run status, quarantined file counts, and drift metrics
* Protected with Pydantic response validation and `slowapi` rate limiting.

### Dual Consumption Layer
1. **React + TypeScript + Vite Web App:** Interactive scheme search, per-scheme Audit A–D evidence cards, risk-score decomposition charts, SHAP waterfall views, and a pipeline freshness status page.
2. **Power BI Desktop (`.pbix`):** Connects directly to PostgreSQL `mart_*` views for industry-wide category comparison and closet-indexing distribution slicing.

---

## 5. Deployment Topology (Local → AWS)

```mermaid
flowchart LR
    Dev["GitHub Repo + GitHub Actions CI"] -->|Test, Lint, Build| EC2["Single AWS EC2 Instance (Docker Compose)"]
    subgraph EC2
        C1["Nginx + React Static Build"]
        C2["FastAPI Container"]
        C3["PostgreSQL Container (EBS Volume)"]
        C4["Scheduler (Cron / Airflow if >= 4 GB RAM)"]
    end
    S3["AWS S3 (Raw Backup, Parquet Snapshots, MLflow Artifacts, DB Dumps)"] <--> EC2
    SSM["AWS SSM Parameter Store (Standard Params: $0)"] --> EC2
    EC2 --> CW["AWS CloudWatch (Logs & Failure Alarms)"]
```

* **Cost Guardrails:** Keep everything inside one EC2 instance running Docker Compose + S3 + SSM Parameter Store (`$0` for standard parameters). Avoid managed RDS, NAT Gateways, and idle Elastic IPs to preserve trial credits.
