from __future__ import annotations

from datetime import date

from sqlalchemy import Boolean, Date, Float, ForeignKey, Index, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from fundtruth.db.session import Base


class DimScheme(Base):
    __tablename__ = "dim_scheme"

    scheme_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    amc: Mapped[str] = mapped_column(String(64), nullable=False)
    scheme_name: Mapped[str] = mapped_column(String(256), nullable=False, unique=True)
    amfi_scheme_code: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True)
    sebi_category: Mapped[str | None] = mapped_column(String(64), nullable=True)
    benchmark_name: Mapped[str | None] = mapped_column(String(128), nullable=True)
    is_index_proxy: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class DimSecurity(Base):
    __tablename__ = "dim_security"

    isin: Mapped[str] = mapped_column(String(16), primary_key=True)
    security_name: Mapped[str] = mapped_column(String(256), nullable=False)
    nse_symbol: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True)
    bse_symbol: Mapped[str | None] = mapped_column(String(32), nullable=True)
    bse_scrip_code: Mapped[str | None] = mapped_column(String(16), nullable=True)


class DimAmfiMcapTier(Base):
    __tablename__ = "dim_amfi_mcap_tier"

    period_end_date: Mapped[date] = mapped_column(Date, primary_key=True)
    isin: Mapped[str] = mapped_column(String(16), primary_key=True)
    company_name: Mapped[str] = mapped_column(String(256), nullable=False)
    avg_mcap_cr: Mapped[float] = mapped_column(Float, nullable=False)
    sebi_tier: Mapped[str] = mapped_column(String(32), nullable=False)


class FactHoldingsMonthly(Base):
    __tablename__ = "fact_holdings_monthly"
    __table_args__ = (Index("ix_holdings_date_isin", "as_of_date", "isin"),)

    scheme_id: Mapped[int] = mapped_column(ForeignKey("dim_scheme.scheme_id"), primary_key=True)
    as_of_date: Mapped[date] = mapped_column(Date, primary_key=True)
    isin: Mapped[str] = mapped_column(String(16), primary_key=True)
    asset_class: Mapped[str] = mapped_column(String(32), nullable=False)
    instrument_name: Mapped[str] = mapped_column(String(256), nullable=False)
    industry: Mapped[str | None] = mapped_column(String(128), nullable=True)
    quantity: Mapped[float] = mapped_column(Float, nullable=False)
    market_value_lacs: Mapped[float] = mapped_column(Float, nullable=False)
    weight_pct: Mapped[float] = mapped_column(Float, nullable=False)
    source_file: Mapped[str] = mapped_column(String(256), nullable=False)


class FactPortfolioMeta(Base):
    __tablename__ = "fact_portfolio_meta"

    scheme_id: Mapped[int] = mapped_column(ForeignKey("dim_scheme.scheme_id"), primary_key=True)
    as_of_date: Mapped[date] = mapped_column(Date, primary_key=True)
    benchmark_name: Mapped[str | None] = mapped_column(String(128), nullable=True)
    scheme_riskometer: Mapped[str | None] = mapped_column(String(64), nullable=True)
    benchmark_riskometer: Mapped[str | None] = mapped_column(String(64), nullable=True)
    equity_weight_pct: Mapped[float] = mapped_column(Float, nullable=False)
    cash_pct: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    holdings_count: Mapped[int] = mapped_column(Integer, nullable=False)
    source_file: Mapped[str] = mapped_column(String(256), nullable=False)


class FactNavDaily(Base):
    __tablename__ = "fact_nav_daily"

    scheme_code: Mapped[str] = mapped_column(String(32), primary_key=True)
    nav_date: Mapped[date] = mapped_column(Date, primary_key=True)
    scheme_name: Mapped[str] = mapped_column(String(256), nullable=False)
    nav: Mapped[float] = mapped_column(Float, nullable=False)
    daily_return: Mapped[float | None] = mapped_column(Float, nullable=True)


class FactTerMonthly(Base):
    __tablename__ = "fact_ter_monthly"

    nsdl_code: Mapped[str] = mapped_column(String(64), primary_key=True)
    scheme_name: Mapped[str] = mapped_column(String(256), primary_key=True)
    ter_month: Mapped[str] = mapped_column(String(7), primary_key=True)
    scheme_category: Mapped[str] = mapped_column(String(128), nullable=False)
    regular_ter_pct: Mapped[float] = mapped_column(Float, nullable=False)
    direct_ter_pct: Mapped[float] = mapped_column(Float, nullable=False)


class FactStockPriceDaily(Base):
    __tablename__ = "fact_stock_price_daily"
    __table_args__ = (Index("ix_stock_price_date", "trade_date"),)

    isin: Mapped[str] = mapped_column(String(16), primary_key=True)
    trade_date: Mapped[date] = mapped_column(Date, primary_key=True)
    exchange: Mapped[str] = mapped_column(String(8), primary_key=True)
    open_price: Mapped[float | None] = mapped_column(Float, nullable=True)
    high_price: Mapped[float | None] = mapped_column(Float, nullable=True)
    low_price: Mapped[float | None] = mapped_column(Float, nullable=True)
    close_price: Mapped[float] = mapped_column(Float, nullable=False)
    volume: Mapped[float | None] = mapped_column(Float, nullable=True)
    turnover_inr: Mapped[float | None] = mapped_column(Float, nullable=True)
    num_trades: Mapped[float | None] = mapped_column(Float, nullable=True)


class FactBenchmarkPriceDaily(Base):
    __tablename__ = "fact_benchmark_price_daily"

    index_name: Mapped[str] = mapped_column(String(64), primary_key=True)
    trade_date: Mapped[date] = mapped_column(Date, primary_key=True)
    close_value: Mapped[float] = mapped_column(Float, nullable=False)
    daily_return: Mapped[float | None] = mapped_column(Float, nullable=True)
    source: Mapped[str] = mapped_column(String(32), nullable=False)



class MartAuditA(Base):
    __tablename__ = "mart_audit_a"

    scheme_id: Mapped[int] = mapped_column(ForeignKey("dim_scheme.scheme_id"), primary_key=True)
    as_of_date: Mapped[date] = mapped_column(Date, primary_key=True)
    mcap_component: Mapped[float] = mapped_column(Float, nullable=False)
    vol_component: Mapped[float] = mapped_column(Float, nullable=False)
    liq_proxy_component: Mapped[float] = mapped_column(Float, nullable=False)
    reconstructed_score: Mapped[float] = mapped_column(Float, nullable=False)
    score_optimistic: Mapped[float] = mapped_column(Float, nullable=False)
    score_conservative: Mapped[float] = mapped_column(Float, nullable=False)
    implied_label: Mapped[str] = mapped_column(String(32), nullable=False)
    disclosed_label: Mapped[str | None] = mapped_column(String(32), nullable=True)
    is_match: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    mcap_coverage_pct: Mapped[float] = mapped_column(Float, nullable=False)


class MartAuditB(Base):
    __tablename__ = "mart_audit_b"

    scheme_id: Mapped[int] = mapped_column(ForeignKey("dim_scheme.scheme_id"), primary_key=True)
    as_of_date: Mapped[date] = mapped_column(Date, primary_key=True)
    disclosed_label: Mapped[str | None] = mapped_column(String(32), nullable=True)
    realized_vol_1y_pct: Mapped[float] = mapped_column(Float, nullable=False)
    downside_vol_1y_pct: Mapped[float] = mapped_column(Float, nullable=False)
    max_drawdown_1y_pct: Mapped[float] = mapped_column(Float, nullable=False)
    var_95_1d_pct: Mapped[float] = mapped_column(Float, nullable=False)
    obs_days: Mapped[int] = mapped_column(Integer, nullable=False)
    label_vol_percentile: Mapped[float | None] = mapped_column(Float, nullable=True)


class MartAuditC(Base):
    __tablename__ = "mart_audit_c"

    scheme_id: Mapped[int] = mapped_column(ForeignKey("dim_scheme.scheme_id"), primary_key=True)
    as_of_date: Mapped[date] = mapped_column(Date, primary_key=True)
    benchmark_name: Mapped[str | None] = mapped_column(String(128), nullable=True)
    benchmark_proxy: Mapped[str | None] = mapped_column(String(128), nullable=True)
    active_share_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
    tracking_error_1y_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
    direct_ter_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
    active_fee_ratio: Mapped[float | None] = mapped_column(Float, nullable=True)

class MartAuditD(Base):
    __tablename__ = "mart_audit_d"

    scheme_id: Mapped[int] = mapped_column(ForeignKey("dim_scheme.scheme_id"), primary_key=True)
    as_of_date: Mapped[date] = mapped_column(Date, primary_key=True)
    split_name: Mapped[str] = mapped_column(String(16), nullable=False)
    actual_forward_vol_pct: Mapped[float] = mapped_column(Float, nullable=False)
    pred_lgbm_pct: Mapped[float] = mapped_column(Float, nullable=False)
    baseline_label_pct: Mapped[float] = mapped_column(Float, nullable=False)
    baseline_trailing_pct: Mapped[float] = mapped_column(Float, nullable=False)
    top_shap_driver: Mapped[str] = mapped_column(String(128), nullable=False)