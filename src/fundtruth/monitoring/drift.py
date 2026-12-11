from __future__ import annotations

import numpy as np
import pandas as pd
from scipy.stats import ks_2samp


def compute_psi(expected: np.ndarray, actual: np.ndarray, bins: int = 5) -> float:
    """Compute Population Stability Index (PSI) between reference and current arrays."""
    expected = expected[~np.isnan(expected)]
    actual = actual[~np.isnan(actual)]
    if len(expected) < 10 or len(actual) < 10:
        return 0.0

    quantiles = np.linspace(0, 100, bins + 1)
    edges = np.unique(np.percentile(expected, quantiles))
    if len(edges) < 3:
        return 0.0

    edges[0] = -np.inf
    edges[-1] = np.inf
    exp_counts = np.histogram(expected, bins=edges)[0] / len(expected)
    act_counts = np.histogram(actual, bins=edges)[0] / len(actual)

    eps = 1e-4
    exp_p = np.clip(exp_counts, eps, None)
    act_p = np.clip(act_counts, eps, None)
    return round(float(np.sum((act_p - exp_p) * np.log(act_p / exp_p))), 4)


def compute_feature_drift(
    train_df: pd.DataFrame,
    test_df: pd.DataFrame,
    feature_cols: list[str],
) -> pd.DataFrame:
    """Compute PSI and two-sample KS p-value for each model feature."""
    rows: list[dict] = []
    for col in feature_cols:
        tr = train_df[col].to_numpy(dtype=float)
        te = test_df[col].to_numpy(dtype=float)
        tr_clean = tr[~np.isnan(tr)]
        te_clean = te[~np.isnan(te)]
        psi = compute_psi(tr_clean, te_clean)
        ks_stat, p_val = (
            ks_2samp(tr_clean, te_clean) if len(tr_clean) >= 5 and len(te_clean) >= 5 else (0.0, 1.0)
        )
        rows.append(
            {
                "feature": col,
                "psi": psi,
                "ks_stat": round(float(ks_stat), 4),
                "ks_pvalue": round(float(p_val), 4),
                "drift_flag": "HIGH" if psi >= 0.25 else ("MODERATE" if psi >= 0.1 else "LOW"),
            }
        )
    return pd.DataFrame(rows).sort_values("psi", ascending=False)