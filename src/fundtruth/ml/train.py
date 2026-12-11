from __future__ import annotations

import json
from pathlib import Path

import lightgbm as lgb
import mlflow
import numpy as np
import optuna
import pandas as pd
import shap
from sklearn.metrics import mean_absolute_error, root_mean_squared_error

from fundtruth.config.settings import settings
from fundtruth.db.session import engine
from fundtruth.ml.features import FEATURE_COLS, build_ml_dataset
from fundtruth.monitoring.drift import compute_feature_drift
from fundtruth.pipelines.load_warehouse import copy_upsert

optuna.logging.set_verbosity(optuna.logging.WARNING)


def split_by_time(
    df: pd.DataFrame,
    train_end: str = "2025-11-30",
    val_end: str = "2026-03-31",
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Strict non-overlapping chronological train / validation / test split."""
    train_df = df[df["as_of_date"] <= pd.Timestamp(train_end)].copy()
    val_df = df[
        (df["as_of_date"] > pd.Timestamp(train_end))
        & (df["as_of_date"] <= pd.Timestamp(val_end))
    ].copy()
    test_df = df[df["as_of_date"] > pd.Timestamp(val_end)].copy()
    return train_df, val_df, test_df


def run_training(staging_root: Path) -> dict[str, object]:
    """Train LightGBM on time-split, compare vs baselines, compute SHAP + PSI drift, and save mart."""
    df = build_ml_dataset(
        pd.read_sql("SELECT * FROM dim_scheme", engine),
        pd.read_sql("SELECT * FROM fact_holdings_monthly", engine),
        pd.read_sql("SELECT * FROM fact_portfolio_meta", engine),
        pd.read_sql("SELECT * FROM fact_nav_daily", engine),
        pd.read_sql("SELECT * FROM mart_audit_a", engine),
        pd.read_sql("SELECT * FROM mart_audit_b", engine),
        pd.read_sql("SELECT * FROM mart_audit_c", engine),
    )

    train_df, val_df, test_df = split_by_time(df)
    x_tr, y_tr = train_df[FEATURE_COLS], train_df["forward_vol_63d_pct"]
    x_val, y_val = val_df[FEATURE_COLS], val_df["forward_vol_63d_pct"]
    x_te, y_te = test_df[FEATURE_COLS], test_df["forward_vol_63d_pct"]

    # Small-sample regularized Optuna search
    def objective(trial: optuna.Trial) -> float:
        params = {
            "objective": "regression",
            "metric": "mae",
            "verbosity": -1,
            "random_state": 42,
            "n_estimators": trial.suggest_int("n_estimators", 30, 120),
            "learning_rate": trial.suggest_float("learning_rate", 0.02, 0.1, log=True),
            "max_depth": trial.suggest_int("max_depth", 2, 4),
            "num_leaves": trial.suggest_int("num_leaves", 4, 12),
            "min_child_samples": trial.suggest_int("min_child_samples", 10, 30),
            "subsample": trial.suggest_float("subsample", 0.7, 1.0),
            "colsample_bytree": trial.suggest_float("colsample_bytree", 0.7, 1.0),
        }
        model = lgb.LGBMRegressor(**params)
        model.fit(x_tr, y_tr)
        preds = model.predict(x_val)
        return float(mean_absolute_error(y_val, preds))

    study = optuna.create_study(direction="minimize")
    study.optimize(objective, n_trials=25)

    # Fit final model on Train+Val for Test evaluation
    tr_val_df = pd.concat([train_df, val_df], ignore_index=True)
    best_params = {
        "objective": "regression",
        "verbosity": -1,
        "random_state": 42,
        **study.best_params,
    }
    final_model = lgb.LGBMRegressor(**best_params)
    final_model.fit(tr_val_df[FEATURE_COLS], tr_val_df["forward_vol_63d_pct"])

    test_preds = final_model.predict(x_te)
    label_baseline_val = float(tr_val_df["forward_vol_63d_pct"].mean())
    base_label_preds = np.full(len(y_te), label_baseline_val)
    base_trail_preds = test_df["trailing_vol_63d_pct"].to_numpy(dtype=float)

    metrics = {
        "n_train": len(train_df),
        "n_val": len(val_df),
        "n_test": len(test_df),
        "test_lgbm_mae": round(float(mean_absolute_error(y_te, test_preds)), 3),
        "test_lgbm_rmse": round(float(root_mean_squared_error(y_te, test_preds)), 3),
        "test_label_baseline_mae": round(float(mean_absolute_error(y_te, base_label_preds)), 3),
        "test_trailing_vol_mae": round(float(mean_absolute_error(y_te, base_trail_preds)), 3),
        "test_trailing_vol_rmse": round(float(root_mean_squared_error(y_te, base_trail_preds)), 3),
    }

    # SHAP explanations on test set
    explainer = shap.TreeExplainer(final_model)
    shap_vals = explainer.shap_values(x_te)
    top_drivers = [
        f"{FEATURE_COLS[int(np.argmax(np.abs(row_sv)))]} ({row_sv[int(np.argmax(np.abs(row_sv)))]:+.2f})"
        for row_sv in shap_vals
    ]

    # Drift report (Train+Val vs Test)
    drift_df = compute_feature_drift(tr_val_df, test_df, FEATURE_COLS)
    clean_dir = staging_root / "clean"
    clean_dir.mkdir(parents=True, exist_ok=True)
    drift_df.to_csv(clean_dir / "drift_report.csv", index=False)

    # Log experiment to local MLflow
    mlflow.set_tracking_uri("sqlite:///mlflow.db")
    mlflow.set_experiment("fundtruth_audit_d")
    with mlflow.start_run(run_name="lightgbm_time_split"):
        mlflow.log_params(best_params)
        mlflow.log_metrics(metrics)
        mlflow.log_artifact(str(clean_dir / "drift_report.csv"))
        (clean_dir / "ml_metrics.json").write_text(json.dumps(metrics, indent=2), encoding="utf-8")

    # Save Test predictions into mart_audit_d
    mart_d = pd.DataFrame(
        {
            "scheme_id": test_df["scheme_id"].astype(int),
            "as_of_date": test_df["as_of_date"].dt.date,
            "split_name": "test",
            "actual_forward_vol_pct": y_te.round(3),
            "pred_lgbm_pct": np.round(test_preds, 3),
            "baseline_label_pct": round(label_baseline_val, 3),
            "baseline_trailing_pct": np.round(base_trail_preds, 3),
            "top_shap_driver": top_drivers,
        }
    )
    copy_upsert(
        mart_d,
        "mart_audit_d",
        [
            "scheme_id",
            "as_of_date",
            "split_name",
            "actual_forward_vol_pct",
            "pred_lgbm_pct",
            "baseline_label_pct",
            "baseline_trailing_pct",
            "top_shap_driver",
        ],
        ["scheme_id", "as_of_date"],
    )
    return {"metrics": metrics, "top_drift": drift_df.head(5).to_dict(orient="records")}


def main() -> None:
    res = run_training(settings.staging_data_dir)
    print("Audit D Training Result:")
    print(json.dumps(res, indent=2))


if __name__ == "__main__":
    main()