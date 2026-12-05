"""Transparent, leakage-safe financial machine learning laboratory.

Protocol
--------
- Features at close ``t`` use only data observed through ``t``.
- The target is the return from ``t`` to ``t+1`` (or its direction).
- The chronological test block is the final 30% by default.
- The final training row is purged so its target does not overlap the test block.
- Scalers are fit inside scikit-learn pipelines, and time-series cross-validation
  is performed only on the training block.
- Models are ranked by cross-validated training score, never by test score.

These controls reduce, but do not eliminate, overfitting and selection bias.
Daily return prediction is extremely noisy; results close to a naive baseline are
the norm and must be reported as such.
"""

from __future__ import annotations

import math

import numpy as np
import pandas as pd
from sklearn.dummy import DummyClassifier, DummyRegressor
from sklearn.ensemble import HistGradientBoostingClassifier, HistGradientBoostingRegressor, RandomForestClassifier, RandomForestRegressor
from sklearn.inspection import permutation_importance
from sklearn.linear_model import Lasso, LinearRegression, LogisticRegression, Ridge
from sklearn.metrics import (
    accuracy_score,
    f1_score,
    mean_absolute_error,
    mean_squared_error,
    precision_score,
    r2_score,
    recall_score,
    roc_auc_score,
)
from sklearn.model_selection import TimeSeriesSplit, cross_val_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from . import data as data_module
from .errors import DataError, InsufficientDataError

MIN_ROWS = 500
DEFAULT_FEATURES = [
    "momentum_5",
    "momentum_21",
    "momentum_63",
    "volatility_21",
    "volatility_63",
    "rsi_14",
    "ma_gap_20",
    "drawdown_63",
    "return_lag_1",
    "return_lag_2",
]


def build_features(ticker: str, start=None, end=None) -> tuple[pd.DataFrame, list[str]]:
    frame = data_module.load_prices(ticker, start, end).copy()
    close = frame["close"].astype(float)
    returns = close.pct_change()
    features = pd.DataFrame(index=frame.index)
    features["momentum_5"] = close.pct_change(5)
    features["momentum_21"] = close.pct_change(21)
    features["momentum_63"] = close.pct_change(63)
    features["volatility_21"] = returns.rolling(21, min_periods=21).std(ddof=1) * math.sqrt(252)
    features["volatility_63"] = returns.rolling(63, min_periods=63).std(ddof=1) * math.sqrt(252)
    gains = returns.clip(lower=0).rolling(14, min_periods=14).mean()
    losses = (-returns.clip(upper=0)).rolling(14, min_periods=14).mean()
    rs = gains / losses.replace(0.0, np.nan)
    features["rsi_14"] = 100.0 - 100.0 / (1.0 + rs)
    features["ma_gap_20"] = close / close.rolling(20, min_periods=20).mean() - 1.0
    features["drawdown_63"] = close / close.rolling(63, min_periods=63).max() - 1.0
    features["return_lag_1"] = returns.shift(1)
    features["return_lag_2"] = returns.shift(2)
    columns = list(DEFAULT_FEATURES)
    if "volume" in frame and frame["volume"].notna().sum() > 100:
        volume = frame["volume"].astype(float)
        features["volume_z_20"] = (volume - volume.rolling(20).mean()) / volume.rolling(20).std(ddof=1)
        columns.append("volume_z_20")
    features["target_return"] = returns.shift(-1)
    features["target_direction"] = (features["target_return"] > 0).astype(int)
    # Keep rows with complete features and a known next-day target.
    features = features.dropna(subset=[*columns, "target_return"])
    if len(features) < MIN_ROWS:
        raise InsufficientDataError(
            f"Only {len(features)} complete feature rows; at least {MIN_ROWS} are required.",
            required=MIN_ROWS,
            available=len(features),
        )
    return features, columns


def _models(task: str, seed: int, include_ensemble: bool) -> dict:
    if task == "direction":
        models = {
            "majority_baseline": DummyClassifier(strategy="most_frequent"),
            "logistic_regression": Pipeline(
                [
                    ("scale", StandardScaler()),
                    ("model", LogisticRegression(max_iter=2000, random_state=seed)),
                ]
            ),
        }
        if include_ensemble:
            models["random_forest"] = RandomForestClassifier(
                n_estimators=200,
                max_depth=5,
                min_samples_leaf=20,
                random_state=seed,
                n_jobs=1,
            )
            models["hist_gradient_boosting"] = HistGradientBoostingClassifier(
                max_iter=200, max_depth=3, learning_rate=0.05, random_state=seed
            )
        return models
    models = {
        "mean_baseline": DummyRegressor(strategy="mean"),
        "linear_regression": Pipeline([("scale", StandardScaler()), ("model", LinearRegression())]),
        "ridge": Pipeline([("scale", StandardScaler()), ("model", Ridge(alpha=1.0))]),
        "lasso": Pipeline([("scale", StandardScaler()), ("model", Lasso(alpha=1e-5, max_iter=5000))]),
    }
    if include_ensemble:
        models["random_forest"] = RandomForestRegressor(
            n_estimators=200,
            max_depth=5,
            min_samples_leaf=20,
            random_state=seed,
            n_jobs=1,
        )
        models["hist_gradient_boosting"] = HistGradientBoostingRegressor(
            max_iter=200, max_depth=3, learning_rate=0.05, random_state=seed
        )
    return models


def _metrics(task: str, y_true: np.ndarray, pred: np.ndarray, proba: np.ndarray | None) -> dict:
    if task == "direction":
        payload = {
            "accuracy": float(accuracy_score(y_true, pred)),
            "precision": float(precision_score(y_true, pred, zero_division=0)),
            "recall": float(recall_score(y_true, pred, zero_division=0)),
            "f1": float(f1_score(y_true, pred, zero_division=0)),
            "positive_share": float(np.mean(y_true)),
            "predicted_positive_share": float(np.mean(pred)),
        }
        if proba is not None and len(np.unique(y_true)) == 2:
            payload["roc_auc"] = float(roc_auc_score(y_true, proba))
        else:
            payload["roc_auc"] = None
        return payload
    return {
        "mae": float(mean_absolute_error(y_true, pred)),
        "rmse": float(math.sqrt(mean_squared_error(y_true, pred))),
        "r_squared": float(r2_score(y_true, pred)) if len(np.unique(y_true)) > 1 else None,
        "directional_accuracy": float(np.mean(np.sign(pred) == np.sign(y_true))),
        "actual_mean": float(np.mean(y_true)),
        "prediction_mean": float(np.mean(pred)),
    }


def run(
    ticker: str,
    *,
    start=None,
    end=None,
    task: str = "direction",
    test_fraction: float = 0.3,
    seed: int = 42,
    include_ensemble: bool = True,
) -> dict:
    if task not in {"direction", "return"}:
        raise DataError("task must be 'direction' or 'return'.")
    if not 0.15 <= test_fraction <= 0.4:
        raise DataError("test_fraction must be between 0.15 and 0.4.")
    features, columns = build_features(ticker, start, end)
    target_col = "target_direction" if task == "direction" else "target_return"
    data = features[[*columns, target_col]].copy()
    split = int(len(data) * (1.0 - test_fraction))
    if split < 300 or len(data) - split < 100:
        raise DataError("The chronological split needs at least 300 training and 100 test rows.")
    # Purge the last training row because its target overlaps the first test feature.
    train = data.iloc[: split - 1]
    test = data.iloc[split:]
    X_train, y_train = train[columns].to_numpy(), train[target_col].to_numpy()
    X_test, y_test = test[columns].to_numpy(), test[target_col].to_numpy()
    cv = TimeSeriesSplit(n_splits=5)
    scoring = "accuracy" if task == "direction" else "neg_mean_squared_error"
    rows = []
    fitted = {}
    for name, model in _models(task, seed, include_ensemble).items():
        cv_scores = cross_val_score(model, X_train, y_train, cv=cv, scoring=scoring)
        model.fit(X_train, y_train)
        pred = model.predict(X_test)
        proba = None
        if task == "direction" and hasattr(model, "predict_proba"):
            proba = model.predict_proba(X_test)[:, 1]
        metrics = _metrics(task, y_test, pred, proba)
        train_pred = model.predict(X_train)
        train_score = (
            float(accuracy_score(y_train, train_pred))
            if task == "direction"
            else float(r2_score(y_train, train_pred))
        )
        primary = metrics["accuracy"] if task == "direction" else -metrics["rmse"]
        rows.append(
            {
                "model": name,
                "cv_mean": float(np.nanmean(cv_scores)),
                "cv_std": float(np.nanstd(cv_scores)),
                "train_score": train_score,
                "test_metrics": metrics,
                "primary_test_score": float(primary),
                "overfit_gap": float(train_score - (metrics["accuracy"] if task == "direction" else metrics["r_squared"] or 0.0)),
                "model_card": _model_card(name, task, columns),
            }
        )
        fitted[name] = (model, pred, proba)
    # Rank by CV, not test performance, to keep the test block untouched by selection.
    best_row = max(rows, key=lambda row: row["cv_mean"])
    best_name = best_row["model"]
    best_model, best_pred, best_proba = fitted[best_name]
    importance = permutation_importance(
        best_model,
        X_test,
        y_test,
        n_repeats=5,
        random_state=seed,
        scoring="accuracy" if task == "direction" else "neg_mean_squared_error",
    )
    importance_rows = sorted(
        [
            {
                "feature": feature,
                "mean_importance": float(importance.importances_mean[i]),
                "std_importance": float(importance.importances_std[i]),
            }
            for i, feature in enumerate(columns)
        ],
        key=lambda row: -row["mean_importance"],
    )
    baseline_name = "majority_baseline" if task == "direction" else "mean_baseline"
    baseline = next(row for row in rows if row["model"] == baseline_name)
    test_dates = [str(ts.date()) for ts in test.index]
    errors = []
    for date, actual, predicted in zip(test_dates, y_test, best_pred):
        errors.append(
            {
                "date": date,
                "actual": float(actual),
                "predicted": float(predicted),
                "absolute_error": float(abs(actual - predicted)),
            }
        )
    errors = sorted(errors, key=lambda row: -row["absolute_error"])[:10]
    return {
        "ticker": str(ticker).upper(),
        "task": task,
        "target": "Next-day simple return direction (1 = positive)" if task == "direction" else "Next-day simple return",
        "features": columns,
        "split": {
            "train_start": str(train.index[0].date()),
            "train_end": str(train.index[-1].date()),
            "test_start": str(test.index[0].date()),
            "test_end": str(test.index[-1].date()),
            "train_rows": int(len(train)),
            "test_rows": int(len(test)),
            "purged_rows": 1,
            "note": "The final training row is purged so its next-day target does not overlap the test block.",
        },
        "protocol": {
            "cv": "Expanding-window TimeSeriesSplit with 5 folds on the training block only.",
            "scaling": "StandardScaler inside each pipeline; fit within each CV fold and on training data.",
            "selection": "Models ranked by mean CV score; test metrics are reported but never used for ranking.",
            "seed": int(seed),
            "test_fraction": test_fraction,
        },
        "models": rows,
        "best_by_cv": best_name,
        "baseline": {
            "model": baseline_name,
            "test_metrics": baseline["test_metrics"],
            "cv_mean": baseline["cv_mean"],
        },
        "permutation_importance": importance_rows,
        "error_analysis": errors,
        "class_balance": {
            "positive_share_train": float(np.mean(y_train)) if task == "direction" else None,
            "positive_share_test": float(np.mean(y_test)) if task == "direction" else None,
        },
        "model_card": {
            "intended_use": "Education and research on cross-validation discipline; not trading signals.",
            "data": "Single synthetic asset; features are price/volume transformations of its own history.",
            "limitations": [
                "Daily return prediction is dominated by noise; small accuracy differences can be chance.",
                "One asset and one historical path cannot establish generalization to other markets.",
                "No transaction costs, borrow, liquidity, or position sizing are included.",
                "Permutation importance is measured on one test block and can be unstable with correlated features.",
                "Synthetic data cannot support claims about real-market predictability.",
            ],
            "ethical_note": "Do not present model output as personalized advice or a promise of returns.",
        },
        "data_notice": data_module.notice_for(str(ticker).upper()),
        "generated_at": pd.Timestamp.utcnow().isoformat(),
    }


def _model_card(name: str, task: str, features: list[str]) -> dict:
    cards = {
        "majority_baseline": ("Naive majority-class baseline." if task == "direction" else "Naive training-mean baseline.", "Reference only."),
        "mean_baseline": ("Naive training-mean baseline.", "Reference only."),
        "logistic_regression": ("L2-regularized logistic regression on standardized features.", "Linear log-odds; interpretable but misspecified for nonlinear dynamics."),
        "linear_regression": ("Ordinary least squares on standardized features.", "Linear conditional mean; sensitive to outliers."),
        "ridge": ("L2-regularized linear regression (alpha=1.0).", "Stabilizes collinear features; still linear."),
        "lasso": ("L1-regularized linear regression (alpha=1e-5).", "Can zero coefficients; scaling-dependent."),
        "random_forest": ("Shallow random forest (200 trees, depth 5, leaf 20).", "Captures nonlinearity; limited depth reduces overfitting; no temporal structure."),
        "hist_gradient_boosting": ("Histogram gradient boosting (200 iterations, depth 3, learning rate 0.05).", "Strong tabular learner; can overfit noisy labels despite constraints."),
    }
    description, caveat = cards.get(name, ("Model.", "Review assumptions."))
    return {
        "model": name,
        "description": description,
        "features": features,
        "hyperparameters_constrained": True,
        "caveat": caveat,
    }


def feature_audit(ticker: str, start=None, end=None) -> dict:
    """Expose feature construction and target alignment for inspection."""
    features, columns = build_features(ticker, start, end)
    return {
        "ticker": str(ticker).upper(),
        "features": columns,
        "rows": int(len(features)),
        "first_date": str(features.index[0].date()),
        "last_date": str(features.index[-1].date()),
        "target_alignment": "feature_t predicts close-to-close return from t to t+1",
        "sample": [
            {
                "date": str(ts.date()),
                **{column: float(row[column]) for column in columns},
                "next_day_return": float(row["target_return"]),
            }
            for ts, row in features.tail(5).iterrows()
        ],
        "definitions": {
            "momentum_n": "close_t / close_{t-n} - 1",
            "volatility_n": "sample standard deviation of daily returns over n days x sqrt(252)",
            "rsi_14": "100 - 100/(1 + average gain/average loss) over 14 days",
            "ma_gap_20": "close / 20-day mean close - 1",
            "drawdown_63": "close / 63-day running maximum - 1",
            "return_lag_n": "daily return lagged n days",
            "volume_z_20": "20-day z-score of volume",
        },
        "data_notice": data_module.notice_for(str(ticker).upper()),
    }
