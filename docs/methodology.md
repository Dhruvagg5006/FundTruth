# FundTruth — Audit Methodology & Approximations

> **Disclaimer:** FundTruth provides educational, reproducible quantitative audits of public mutual fund disclosures. It does not issue buy/sell recommendations or investment advice.

---

## Audit A: Deterministic Risk-o-meter Reconstruction

Per **SEBI Circular `SEBI/HO/IMD/DF3/CIR/P/2020/197` (Annexure A)** and **SEBI Master Circular `HO/24/13/11(1)2026-IMD-POD-1/I/7602/2026` (page 432)**, equity-scheme Risk-o-meter values are evaluated as on the last day of each month using AUM-weighted holdings scores.

### 1. Indian Equity Securities (`3(ii)`)
For each equity holding $i$ with portfolio weight $w_i = \frac{\text{Market Value}_i}{\text{Total Net Assets}}$:

1. **Market Capitalisation Value ($M_i$, Table 4):**
   Using the latest AMFI half-yearly Market Capitalisation categorization (`Large Cap` = rank 1–100, `Mid Cap` = 101–250, `Small Cap` = 251+):
   * Large Cap → `5`
   * Mid Cap → `7`
   * Small Cap → `9`
   * *IPO / Newly Listed (`3(ii)(d)`):* Compare month-end market cap from `nse_mcap` against AMFI tier thresholds.

2. **Volatility Value ($V_i$, Table 5):**
   Daily price return standard deviation $\sigma_i$ over the **past 2 years** of daily close prices:
   * $\sigma_i \le 1\%$ → `5`
   * $\sigma_i > 1\%$ → `6`
   * *Multi-exchange rule:* If traded on both NSE and BSE, take the **most conservative (highest)** volatility value across exchanges.
   * *IPO rule (`3(ii)(d)`):* First 3 months of trading assigned `6`.

3. **Impact Cost / Liquidity Value ($L_i$, Table 6):**
   Based on 3-month average impact cost including the evaluation month:
   * $\le 1\%$ → `5`
   * $> 1\% \text{ to } \le 2\%$ → `7`
   * $> 2\%$ → `9`
   * *Multi-exchange rule:* Average across exchanges. *IPO rule:* First 3 months assigned `5`.

4. **Equity Component Score:**
   $$\text{Portfolio Market Cap} = \sum_{i \in \text{Equity}} w_i M_i, \quad \text{Portfolio Volatility} = \sum_{i \in \text{Equity}} w_i V_i, \quad \text{Portfolio Impact Cost} = \sum_{i \in \text{Equity}} w_i L_i$$
   $$\text{Equity Risk Contribution} = \frac{\text{Portfolio Market Cap} + \text{Portfolio Volatility} + \text{Portfolio Impact Cost}}{3}$$

### 2. Non-Equity Portfolio Components (`3(iii)–(xi)`)
* **Equity Derivatives (`3(iii)`):** Hedged cash + matching short futures positions are excluded; excess derivative exposure is scored using futures/options rules (`5` or `6`).
* **REITs & InvITs (`3(vii)`):** Assigned risk value `7` (weighted by $w_i$).
* **Gold & Gold ETFs (`3(viii)`):** Assigned risk value `4`.
* **Foreign Securities & Overseas ETFs (`3(ix)–(x)`):** Assigned risk value `7`.
* **Domestic Mutual Fund Units (`3(x)`):** Mapped by underlying scheme Risk-o-meter (`1` Low through `6` Very High, Table 10).
* **Cash & Net Current Assets / TREPS (`3(xi)`):** Assigned risk value `1`.
* **Debt Securities (`3(i)`):** For minor G-Sec/T-Bill cash-management holdings in equity schemes, G-Sec/TREPS/AAA PSU map to `1` for credit & liquidity risk and Macaulay duration tier (`Table 2`).

### 3. Final Portfolio Risk Value & Label Mapping (`Table 11`)
$$\text{Total Risk Value} = \text{Equity Risk Contribution} + \sum_{j \notin \text{Equity}} w_j \cdot R_j$$

| Total Risk Value | Risk-o-meter Level |
| :--- | :--- |
| $\le 1$ | Low |
| $> 1 \text{ to } \le 2$ | Low to Moderate |
| $> 2 \text{ to } \le 3$ | Moderate |
| $> 3 \text{ to } \le 4$ | Moderately High |
| $> 4 \text{ to } \le 5$ | High |
| $> 5$ | **Very High** |

### Explicit Approximation: Impact Cost Liquidity Proxy
Because no free historical per-stock NSE/BSE order-book impact-cost archive is available across all listed equities:
* **Approximation:** We construct a documented **3-month average daily turnover & volume proxy** from NSE `TURNOVER_LACS` and BSE `TtlTrfVal` (calibrated against market-cap tier and AMFI/NSE liquidity tiers, e.g., high-turnover large/mid caps $\le 1\% \to 5$, moderate turnover $\to 7$, illiquid tail $> 2\% \to 9$).
* **Sensitivity Flag:** Audit A always reports **both** the reconstructed score under the proxy and the **min/max score bounds** under optimistic (`L=5`) vs. conservative (`L=9`) assumptions so any label mismatch is provably independent of the proxy when bounds agree.

---

## Audit B: Within-Label Realized Risk Dispersion

Because nearly all equity schemes carry the `"Very High"` Risk-o-meter label, Audit B measures how widely realized risk actually varies inside that single label over rolling 1-year (`252` trading days) and 2-year (`504` trading days) windows of Direct-Growth daily NAV returns $r_t = \frac{\text{NAV}_t}{\text{NAV}_{t-1}} - 1$:

* **Annualized Volatility:** $\sigma_{\text{ann}} = \text{std}(r_t) \times \sqrt{252}$
* **Downside Deviation (MAR = 0%):** $\sigma_{\text{down}} = \sqrt{\frac{252}{N} \sum \min(r_t, 0)^2}$
* **Maximum Drawdown:** $\min_t \left( \frac{\text{NAV}_t}{\max_{s \le t} \text{NAV}_s} - 1 \right)$
* **Historical 95% Daily VaR & CVaR (Expected Shortfall)**
* **Dispersion Metrics:** Interquartile range (IQR), min–max spread, and within-label category percentile per scheme-month.

---

## Audit C: Activeness vs. Fee (TER)

Evaluates whether an actively priced scheme delivers active portfolio differentiation relative to its stated benchmark:

1. **Active Share (Holdings-Based):**
   $$\text{Active Share}_t = \frac{1}{2} \sum_{i \in U} \left| w_{\text{fund}, i, t} - w_{\text{bench}, i, t} \right|$$
   computed over normalized equity weights (`sum = 1.0`).
   * *Benchmark Weight Sources:*
     * **Direct index-fund monthly proxy** (e.g., Nippon India Nifty 100 ETF / Midcap 150 / Smallcap 250 across 34 months, Motilal Oswal Nifty 500 `YO18`).
     * **Cap-weighted approximation** (for benchmarks like `BSE 250 SmallCap` where monthly index-fund weights are unavailable: index constituents joined with month-end `nse_mcap`, labelled `MCAP_APPROX` in `fact_benchmark_weights`).
2. **Tracking Error (Return-Based):**
   $$\text{TE}_t = \text{std}\left(r_{\text{fund}, d} - r_{\text{bench}, d}\right) \times \sqrt{252}$$
   over rolling 252-day windows using Direct-Growth NAV returns vs. benchmark TRI / index-fund NAV returns.
3. **Fee Efficiency Comparison:**
   Compares Direct Plan Total TER (`fact_ter_monthly`) against Active Share, Tracking Error, and **Active Fee Ratio** ($\frac{\text{TER}}{\text{Active Share}}$) within each SEBI equity category.

---

## Audit D: Forward Risk Forecasting (ML)

Tests whether holdings-derived and market features predict **forward 3-month (`63` trading days) and 6-month (`126` trading days) realized annualized NAV volatility** better than simple baselines.

### Strict Leakage-Free Design
1. **Temporal Split Only:** Train on earlier scheme-months (e.g., `2024-01` to `2025-09`), validate on mid window (`2025-10` to `2026-03`), test strictly out-of-time (`2026-04` to `2026-09`). Target windows strictly follow `as_of_date + 1 day`. Never use random k-fold splits across dates.
2. **Mandatory Baselines:**
   * *Baseline 1 (Label Baseline):* Historical mean forward volatility of the scheme's Risk-o-meter bucket.
   * *Baseline 2 (Persistence Baseline):* Trailing 63-day / 252-day realized NAV volatility.
3. **Feature Families (computed strictly at `as_of_date`):**
   * Holdings composition: Large/Mid/Small-cap %, Cash %, Top-10 concentration (HHI), sector shares, portfolio turnover proxy.
   * Holdings-implied stock features: weighted 2-yr stock volatility, weighted 3-mo liquidity/turnover, weighted average market cap.
   * Benchmark & macro context: Active Share, trailing tracking error, trailing NAV drawdown & skewness.
4. **Model, Interpretability & Drift Monitoring:**
   * **LightGBM Regressor** tuned with **Optuna** on time-series validation folds, tracked in **MLflow** (`MAE`, `RMSE`, $R^2$, Spearman rank correlation).
   * **SHAP (`TreeExplainer`)**: Global feature importance + per-scheme audit explanations.
   * **Monitoring (`SciPy`):** Population Stability Index (**PSI**) and Kolmogorov-Smirnov (**KS**) tests comparing inference-month feature/prediction distributions against the training baseline, plus rolling realized residual decay checks.
