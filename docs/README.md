# FundTruth — Complete Project Overview & Implementation Guide

> **Educational Analytics Only — Not Investment Advice.**  
> No performance metric, model accuracy, or investor cost-saving is claimed until measured on out-of-time evaluation splits.

---

## 1. Project Purpose & Central Question

Indian equity mutual funds disclose three core promises to retail investors:
1. **Risk-o-meter label** (Low, Low to Moderate, Moderate, Moderately High, High, Very High)
2. **SEBI category** (Large Cap, Mid Cap, Small Cap, Flexi Cap, Multi Cap, Focused, ELSS)
3. **Active management & fee** (Direct/Regular Total Expense Ratio — TER)

**Central Audit Question:**  
*Does a mutual fund scheme's disclosed label, category, and fee match what its disclosed portfolio holdings and realized NAV/stock price history actually show?*

### Why This Matters (Reframed Question)
As Value Research noted, nearly all equity funds cluster into the **"Very High"** riskometer bucket, reducing label resolution. FundTruth therefore audits **both**:
* **Regulatory Compliance** (does SEBI's deterministic formula on disclosed holdings reproduce the disclosed label?), and
* **Label Information Content & Fee Value** (how widely does realized risk vary *inside* the same label, and are active-fee funds genuinely active vs. their benchmarks?).

---

## 2. The Four Audits

| Audit | Question | Method | Primary Output |
| :--- | :--- | :--- | :--- |
| **A. Label Compliance** | Does the disclosed riskometer match a deterministic reconstruction from holdings? | SEBI Circular `SEBI/HO/IMD/DF3/CIR/P/2020/197` Annexure A & Mar 2026 Master Circular equity scoring (Market Cap, 2-yr daily volatility, 3-mo avg liquidity/impact proxy) | Reconstructed score, implied label, match/mismatch flag |
| **B. Label Dispersion** | How much does realized risk vary *within* a single riskometer label? | Cross-scheme dispersion of realized annualized volatility, downside deviation, max drawdown, and VaR within `"Very High"` | Dispersion distributions & category percentiles |
| **C. Activeness vs. Fee** | Is the fund genuinely active relative to its Total Expense Ratio (TER)? | Active Share (`0.5 * sum(|w_fund - w_bench|)`) + annualized Tracking Error vs. benchmark, compared against Direct Plan TER | Closet-indexer / fee-efficiency quadrant |
| **D. Forward Risk (ML)** | Can holdings + market features forecast forward realized risk better than the label or trailing volatility? | LightGBM vs. naive baselines (riskometer label, trailing volatility) using strict time-split evaluation, Optuna tuning, SHAP explanations, and PSI/KS drift checks | Out-of-time RMSE/MAE vs. baselines + SHAP drivers |

---

## 3. Scope Boundaries

* **In Scope:** Indian open-ended equity schemes across 7 categories (**Large Cap, Mid Cap, Small Cap, Flexi Cap, Multi Cap, Focused, ELSS**), **Direct-Growth** plans for primary analytics (with Regular-Growth stored for TER/fee comparison).
* **Out of Scope (ADR-0001):** Debt and hybrid schemes (require instrument-level credit ratings, Macaulay duration, and dirty-price/structure metadata).
* **Processing Model (ADR-0002):** Batch daily & monthly data on a single machine (`PostgreSQL + Pandas + Parquet`). No Spark, Kafka, or streaming.

---

## 4. Technology Stack

| Layer | Choice | Role in FundTruth |
| :--- | :--- | :--- |
| **Language** | Python `3.11/3.12` (currently `3.9.6` local), SQL | Pipelines, parsers, audits, ML, API |
| **Ingestion** | `httpx`, `tenacity`, `openpyxl`, `xlrd`, `pdfplumber` | Source adapters, Excel/PDF parsing |
| **Processing & Quality** | `pandas`, `pyarrow` (Parquet), `rapidfuzz`, `pandera` | Cleaning, ISIN resolution, schema gates, quarantine |
| **Database** | `PostgreSQL`, `SQLAlchemy 2`, `Alembic` | Core warehouse, SCD history, marts, migrations |
| **Orchestration** | Scheduler-agnostic CLI tasks; `Apache Airflow` locally / `cron` or `EventBridge` on AWS | Daily/monthly scheduling & backfills |
| **ML & Monitoring** | `scikit-learn`, `LightGBM`, `Optuna`, `SHAP`, `MLflow` (local), `SciPy` (PSI/KS) | Audit D training, explainability, drift detection |
| **Backend API** | `FastAPI`, `Pydantic`, `slowapi` | Versioned `/api/v1` endpoints, rate limiting |
| **Frontend & BI** | `React`, `TypeScript`, `Vite` + `Power BI Desktop` | Scheme search, audit dossiers, industry dashboard |
| **Testing & Quality** | `pytest`, `httpx` test client, `Ruff`, `pre-commit`, `Locust` | Unit/integration/E2E/load tests, linting |
| **DevOps & Cloud** | `Docker`, `Docker Compose`, `GitHub Actions`, `Terraform`, AWS (`EC2`, `S3`, `CloudWatch`, `SSM Parameter Store`) | Containerization, CI/CD, single-node hosting |

**Explicitly Excluded (unless triggered by real bottlenecks):** Spark, Kafka, Redis, MongoDB, Fabric/Delta Lake, LLM/RAG/PyTorch, Kubernetes, Lambda, dbt.

---

## 5. Complete 16-Step Implementation Roadmap

> **Rule:** Confirm every checkpoint works locally before advancing to the next step. Start the AWS billing clock only at Step 14.

| Step | Phase | Concrete Tasks & Deliverables | Current Status |
| :---: | :--- | :--- | :--- |
| **1** | Research | Prior-art audit, problem framing, reframed label-resolution question | **Done** |
| **2** | Blueprint & Architecture | Audits A–D specification, Raw → Core → Marts data flow | **Done** |
| **3** | Tech Stack | Tool choices, exclusions, AWS & Power BI license checks | **Done** |
| **4** | Repository Scaffold | Initialize `fundtruth/` tree (`src/`, `tests/`, `migrations/`, `sql/`, `frontend/`, `infra/`, `.github/`), `pyproject.toml`, `.gitignore`, GitHub repo | **Next (with Step 5)** |
| **5** | Dev Environment | Python venv (`3.11/3.12` recommended; `3.9.6` detected), install `pandera`, `pytest`, `ruff`, verify Docker Desktop, Node.js, PostgreSQL | **Ready** |
| **6** | Data Acquisition & Engineering | **Data gathered (`1,999` files, `602.36 MB`, 4 AMCs, 3 yrs).** Next: build idempotent adapters (HDFC image-hash Riskometer decoder, Nippon multi-sheet `.xlsx`-in-`.xls` parser, PPFAS `.xls/.xlsx` parser, Motilal Oswal parser, AMFI NAV/MCap/TER, NSE+BSE+YF prices), ISIN resolver, Pandera quality checks, Parquet staging + quarantine | **Data Collected; Code Next** |
| **7** | Database & SQL | PostgreSQL schema (`dim_scheme`, `dim_security`, `fact_holdings`, `fact_nav`, `fact_stock_price`, `fact_ter`, `fact_riskometer_label`, `fact_benchmark_weights`), Alembic migrations, SQL views/marts for Audits A, B, C | Pending |
| **8** | Machine Learning (Audit D) | Leakage-free time-split feature engineering, naive baselines (Riskometer label & trailing vol), LightGBM + Optuna tuning, MLflow experiment tracking, SHAP global/per-scheme explanations | Pending |
| **9** | Backend APIs | FastAPI `/api/v1` routers (`/schemes`, `/schemes/{id}/audit`, `/leaderboards`, `/quality/status`, `/health`), Pydantic schemas, `slowapi` rate limiting | Pending |
| **10** | Frontend & Power BI | React + TypeScript + Vite web app (search, Audit A–D evidence dossier, SHAP plots, data quality page) + Power BI Desktop `.pbix` over marts | Pending |
| **11** | Integration | Wire CLI pipelines into Airflow DAGs (`airflow/dags/`), run full end-to-end backfill (`Jan 2024 – Dec 2026`) + incremental update test | Pending |
| **12** | Testing & Optimization | `pytest` unit/integration/API tests, SQL query indexing/EXPLAIN tuning, Locust API load tests | Pending |
| **13** | Dockerize | Multi-service `docker-compose.yml` (Postgres, FastAPI, React/Nginx, optional Airflow) verified cleanly end-to-end | Pending |
| **14** | AWS Deployment | Check AWS credits/expiry, set `$5` & `$20` billing alerts, provision single EC2 + S3 + SSM via Terraform, deploy Compose stack | Pending |
| **15** | CI/CD & Monitoring | GitHub Actions (Ruff, pytest, build, deploy), CloudWatch logs/alarms, PSI/KS data drift & model decay checks | Pending |
| **16** | Documentation & Resume | Architecture diagrams, demo video/screenshots, methodology limitations, resume bullets strictly from measured numbers | Pending |

---

## 6. Target Repository Structure

```text
fundtruth/
├── .github/workflows/          # CI/CD pipelines (Step 15)
├── .gitignore                  # Ignores data/raw/, data/staging/, .env, mlruns/
├── pyproject.toml              # Package metadata, dependencies, Ruff & pytest config
├── README.md                   # Entry point & quickstart
├── docs/                       # Project documentation (this directory)
│   ├── README.md               # Master overview & 16-step implementation guide
│   ├── architecture/           # ARCHITECTURE.md & diagrams
│   ├── decisions/              # ADRs 0001–0005
│   ├── runbooks/               # Operations, backfill, and incident runbooks
│   ├── data_sources.md         # Verified source inventory & quirks
│   └── methodology.md          # Audits A–D math, SEBI rules, & approximations
├── src/fundtruth/
│   ├── config/                 # Pydantic settings from env vars (no secrets in code)
│   ├── db/                     # SQLAlchemy 2 models, engine, sessions
│   ├── ingestion/adapters/     # One adapter per source (hdfc, nippon, ppfas, motilal, amfi, bse, nse, yf, benchmarks)
│   ├── transform/              # Normalization, ISIN resolution, corporate-action/name matching
│   ├── quality/                # Pandera schemas, weight-sum checks, NAV jump checks, quarantine writer
│   ├── audits/                 # Deterministic Audit A, Audit B dispersion, Audit C active share & TE
│   ├── ml/                     # Audit D features, time-split trainer, Optuna, SHAP, MLflow registry
│   ├── monitoring/             # Pipeline health, PSI/KS data drift, model decay
│   ├── api/                    # FastAPI app, /api/v1 routers, Pydantic response schemas, slowapi
│   └── pipelines/              # Idempotent CLI tasks (Airflow/cron invoke these)
├── migrations/                 # Alembic DB migrations
├── sql/                        # Marts, views, and analytical queries
│   ├── views/
│   └── queries/
├── airflow/dags/               # Thin DAGs calling src/fundtruth/pipelines CLI tasks
├── frontend/                   # React + TypeScript + Vite UI
├── infra/
│   ├── docker/                 # Dockerfiles & docker-compose.yml
│   └── terraform/              # AWS EC2, S3, IAM, SSM, Budget IaC
├── dashboards/powerbi/         # .pbix workbook & exported screenshots
├── notebooks/                  # Ad-hoc exploration only (never production code)
├── data/
│   ├── raw/                    # Git-ignored raw files (currently 1,999 files / 602.36 MB)
│   ├── staging/                # Git-ignored Parquet cleaned & quarantined layers
│   └── samples/                # Tiny committed fixtures for unit/CI tests
├── tests/
│   ├── unit/
│   ├── integration/
│   ├── e2e/
│   ├── performance/            # Locust load tests
│   └── fixtures/
└── scripts/                    # Developer helper scripts
```

---

## 7. Related Documentation

* [Plain-English Guide: What We Built, Datasets & Results So Far](file:///c:/Users/Dell/Desktop/FUNDTRUTH/docs/PROGRESS_AND_DATA_EXPLAINED.md)
* [System & Data Architecture](file:///c:/Users/Dell/Desktop/FUNDTRUTH/docs/architecture/ARCHITECTURE.md)
* [Verified Data Sources & Format Quirks](file:///c:/Users/Dell/Desktop/FUNDTRUTH/docs/data_sources.md)
* [Audits A–D Methodology & Approximations](file:///c:/Users/Dell/Desktop/FUNDTRUTH/docs/methodology.md)
* [Engineering Decisions (ADRs)](file:///c:/Users/Dell/Desktop/FUNDTRUTH/docs/decisions/README.md)
