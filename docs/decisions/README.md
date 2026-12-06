# Architecture Decision Records (ADRs)

## ADR-0001: Equity-Only Scope
* **Status:** Accepted
* **Context:** Mutual funds span equity, debt, hybrid, and commodity schemes. Debt and hybrid SEBI Risk-o-meter rules require credit rating, Macaulay duration, dirty price, and bespoke/embedded option structure metadata that are inconsistent across monthly disclosures.
* **Decision:** Scope FundTruth strictly to **7 open-ended Indian equity categories** (Large Cap, Mid Cap, Small Cap, Flexi Cap, Multi Cap, Focused, ELSS) using **Direct-Growth** plans for primary analytics.
* **Consequence:** Clean, reproducible SEBI equity reconstruction (Audit A) and Active Share (Audit C); debt/hybrid schemes are out of scope.

## ADR-0002: Single-Machine Batch Stack (No Spark, No Streaming)
* **Status:** Accepted
* **Context:** Monthly portfolios and daily NAV/bhavcopy files arrive in batch and total `< 1 GB` raw (`~1M` rows per large price table).
* **Decision:** Use **Python + Pandas + PyArrow (Parquet) + PostgreSQL** on a single node. Explicitly exclude Spark, Kafka, Redis, MongoDB, Delta Lake, and Kubernetes.
* **Consequence:** Zero distributed-infrastructure overhead, faster iteration, lower AWS cost, and honest architectural justification in technical interviews.

## ADR-0003: Scheduler-Agnostic CLI Pipelines
* **Status:** Accepted
* **Context:** Apache Airflow recommends `>= 4 GB` RAM, which may strain smaller EC2 trial instances, whereas local development benefits from Airflow DAG observability.
* **Decision:** Implement every ingestion, transform, audit, and ML step as an **idempotent CLI command** in `src/fundtruth/pipelines/`. Airflow DAGs (`airflow/dags/`) only shell out to these commands.
* **Consequence:** Can run Airflow in Docker Compose locally and switch seamlessly to `cron` or AWS EventBridge in production without rewriting pipeline logic.

## ADR-0004: React + FastAPI with Versioned API Contract
* **Status:** Accepted
* **Context:** We need interactive per-scheme audit evidence alongside an executive Power BI view.
* **Decision:** Expose precomputed PostgreSQL marts through a typed **FastAPI `/api/v1`** service (Pydantic + `slowapi`), consumed by a **React + TypeScript + Vite** frontend, while Power BI connects directly to `mart_*` views.
* **Consequence:** Clean frontend/backend decoupling, Swagger/OpenAPI auto-docs, and strong SWE + Data Engineering portfolio signal.

## ADR-0005: Multi-AMC Breadth & Dual-Exchange Continuity (NSE + BSE + Yahoo Finance)
* **Status:** Accepted (Added post-Data Discovery)
* **Context:** Relying on a single AMC (`60` HDFC scheme-months) is insufficient for Audit D LightGBM time-split training and Audit B dispersion. Additionally, `nsearchives.nseindia.com` throttles bulk requests (`403`) after extended scraping.
* **Decision:** Combine **4 AMCs** (`HDFC`, `Nippon India`, `PPFAS`, `Motilal Oswal` covering `Jan 2024 – Oct 2026` across all 7 categories) and stitch **NSE Bhavcopy (`Dec 2023 – Jan 2025`) + BSE UDiFF Bhavcopy (`Jan 2025 – Dec 2026`) + Yahoo Finance (`Dec 2023 – Dec 2026`)**, plus `bseindices.com` for BSE 250 SmallCap.
* **Consequence:** Zero calendar gaps across the 3-year price window, ISIN-keyed exchange data, dual-exchange volatility verification per SEBI rules, and sufficient cross-sectional + temporal breadth for ML.
