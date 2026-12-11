import numpy as np
import pandas as pd

from fundtruth.ml.train import split_by_time
from fundtruth.monitoring.drift import compute_psi


def test_time_split_has_no_overlap() -> None:
    df = pd.DataFrame(
        {
            "as_of_date": pd.to_datetime(["2025-06-30", "2026-01-31", "2026-06-30"]),
            "val": [1, 2, 3],
        }
    )
    tr, va, te = split_by_time(df)
    assert tr["as_of_date"].max() < va["as_of_date"].min()
    assert va["as_of_date"].max() < te["as_of_date"].min()


def test_psi_detects_shift() -> None:
    rng = np.random.default_rng(1)
    base = rng.normal(10.0, 1.0, 200)
    same = rng.normal(10.0, 1.0, 200)
    shifted = rng.normal(15.0, 1.0, 200)
    assert compute_psi(base, same) < 0.1
    assert compute_psi(base, shifted) > 0.25