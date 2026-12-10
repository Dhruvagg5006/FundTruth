import numpy as np
import pandas as pd

from fundtruth.audits.audit_b_dispersion import compute_audit_b
from fundtruth.audits.audit_c_activeness import compute_active_share


def test_active_share_bounds() -> None:
    bench = {"INE1": 50.0, "INE2": 50.0}
    # Identical portfolio -> 0% active share
    assert compute_active_share({"INE1": 50.0, "INE2": 50.0}, bench) == 0.0
    # Completely disjoint -> 100% active share
    assert compute_active_share({"INE3": 100.0}, bench) == 100.0
    # Half overlap -> 50% active share
    assert compute_active_share({"INE1": 50.0, "INE3": 50.0}, bench) == 50.0


def test_audit_b_dispersion() -> None:
    schemes = pd.DataFrame(
        [
            {"scheme_id": 1, "amfi_scheme_code": "118955", "sebi_category": "Flexi Cap", "is_index_proxy": False},
            {"scheme_id": 2, "amfi_scheme_code": "119018", "sebi_category": "Large Cap", "is_index_proxy": False},
        ]
    )
    meta = pd.DataFrame(
        [
            {"scheme_id": 1, "as_of_date": "2026-10-31", "scheme_riskometer": "Very High"},
            {"scheme_id": 2, "as_of_date": "2026-10-31", "scheme_riskometer": "Very High"},
        ]
    )
    dates = pd.bdate_range("2025-11-01", "2026-10-31")
    rng = np.random.default_rng(42)
    r1 = rng.normal(0.0005, 0.015, len(dates))
    r2 = rng.normal(0.0005, 0.008, len(dates))
    nav = pd.concat(
        [
            pd.DataFrame({"scheme_code": "118955", "nav_date": dates, "nav": 100 * np.cumprod(1 + r1), "daily_return": r1}),
            pd.DataFrame({"scheme_code": "119018", "nav_date": dates, "nav": 100 * np.cumprod(1 + r2), "daily_return": r2}),
        ],
        ignore_index=True,
    )

    out = compute_audit_b(schemes, nav, meta)
    assert len(out) == 2
    s1_vol = out.loc[out["scheme_id"] == 1, "realized_vol_1y_pct"].iloc[0]
    s2_vol = out.loc[out["scheme_id"] == 2, "realized_vol_1y_pct"].iloc[0]
    assert s1_vol > s2_vol