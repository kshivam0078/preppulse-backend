"""
ML Prediction module — per-student, per-subject score trend prediction.

Logic:
  1. Group assessment history by (student_code, subject).
  2. Sort attempts by test_date, assign attempt_number (1, 2, 3 …).
  3. Fit a LinearRegression: X = attempt_number, y = percentage scored.
  4. Predict the NEXT attempt's percentage (attempt_number = last + 1).
  5. Report slope (positive = improving, negative = declining) and R² fit.

Why LinearRegression?
  - Simplest interpretable model for ordered time-series data.
  - Easy to explain: slope tells the examiner by how many % points a student
    improves (or drops) per test.
  - Baseline: a student scoring 60, 65, 70 has slope=5 and next_pred≈75.
"""

import pandas as pd
import numpy as np
from sklearn.linear_model import LinearRegression
from sklearn.metrics import r2_score


def _fit_student_subject(group: pd.DataFrame) -> dict:
    """Fit one regression for a single (student, subject) group."""
    group = group.sort_values("test_date").reset_index(drop=True)
    group["attempt_no"] = range(1, len(group) + 1)

    X = group[["attempt_no"]].values
    y = group["percentage"].values

    if len(group) < 2:
        # Cannot fit a line on a single point — return the raw score as-is
        return {
            "attempts": len(group),
            "avg_percentage": round(float(y.mean()), 2),
            "slope": 0.0,
            "r2": None,
            "last_score": round(float(y[-1]), 2),
            "predicted_next": round(float(y[-1]), 2),
            "trend": "insufficient data",
        }

    model = LinearRegression().fit(X, y)
    next_attempt = np.array([[len(group) + 1]])
    predicted = float(model.predict(next_attempt)[0])
    predicted = max(0.0, min(100.0, predicted))  # clamp to [0, 100]

    slope = float(model.coef_[0])
    r2 = float(r2_score(y, model.predict(X))) if len(group) >= 3 else None

    if slope > 2:
        trend = "improving"
    elif slope < -2:
        trend = "declining"
    else:
        trend = "stable"

    return {
        "attempts": len(group),
        "avg_percentage": round(float(y.mean()), 2),
        "slope": round(slope, 2),
        "r2": round(r2, 3) if r2 is not None else None,
        "last_score": round(float(y[-1]), 2),
        "predicted_next": round(predicted, 2),
        "trend": trend,
    }


def predict_all(df: pd.DataFrame) -> list[dict]:
    """
    Run prediction for every (student_code, subject) pair in df.

    df must have columns: student_id, subject, test_date, percentage
    Returns a list of dicts ready for JSON serialisation.
    """
    if df.empty:
        return []

    results = []
    for (student, subject), grp in df.groupby(["student_id", "subject"]):
        stats = _fit_student_subject(grp)
        results.append(
            {
                "student_code": student,
                "subject": subject,
                **stats,
            }
        )

    # Sort: declining trends first so teachers see at-risk students on top
    order = {"declining": 0, "stable": 1, "improving": 2, "insufficient data": 3}
    results.sort(key=lambda r: (order.get(r["trend"], 9), r["avg_percentage"]))
    return results
