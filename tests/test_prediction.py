"""Tests for the ML prediction module (backend/prediction.py)."""
import pandas as pd
from backend.prediction import predict_all, _fit_student_subject


def _make_df(records):
    """Helper: build a percentage-bearing DataFrame from a list of dicts."""
    df = pd.DataFrame(records)
    df["percentage"] = (df["score"] / df["max_score"] * 100).round(2)
    return df


# ---------------------------------------------------------------------------
# _fit_student_subject tests
# ---------------------------------------------------------------------------

def test_single_attempt_returns_same_score():
    """One attempt → cannot fit a line, predicted_next equals last score."""
    grp = _make_df([{"student_id": "S1", "subject": "Physics",
                     "test_date": "2026-08-01", "score": 15, "max_score": 20}])
    result = _fit_student_subject(grp)
    assert result["attempts"] == 1
    assert result["predicted_next"] == result["last_score"]
    assert result["trend"] == "insufficient data"


def test_improving_trend():
    """Consistently rising scores should produce a positive slope and 'improving' trend."""
    grp = _make_df([
        {"student_id": "S1", "subject": "Chemistry", "test_date": "2026-08-01", "score": 10, "max_score": 20},
        {"student_id": "S1", "subject": "Chemistry", "test_date": "2026-08-15", "score": 14, "max_score": 20},
        {"student_id": "S1", "subject": "Chemistry", "test_date": "2026-09-01", "score": 18, "max_score": 20},
    ])
    result = _fit_student_subject(grp)
    assert result["slope"] > 0
    assert result["trend"] == "improving"
    assert result["predicted_next"] > result["last_score"]


def test_declining_trend():
    """Consistently falling scores should produce a negative slope and 'declining' trend."""
    grp = _make_df([
        {"student_id": "S2", "subject": "Maths", "test_date": "2026-08-01", "score": 18, "max_score": 20},
        {"student_id": "S2", "subject": "Maths", "test_date": "2026-08-15", "score": 13, "max_score": 20},
        {"student_id": "S2", "subject": "Maths", "test_date": "2026-09-01", "score": 8, "max_score": 20},
    ])
    result = _fit_student_subject(grp)
    assert result["slope"] < 0
    assert result["trend"] == "declining"


def test_predicted_clamped_to_0_100():
    """Prediction must never exceed [0, 100] even with extreme data."""
    grp = _make_df([
        {"student_id": "S3", "subject": "Biology", "test_date": "2026-08-01", "score": 19, "max_score": 20},
        {"student_id": "S3", "subject": "Biology", "test_date": "2026-08-15", "score": 20, "max_score": 20},
        {"student_id": "S3", "subject": "Biology", "test_date": "2026-09-01", "score": 20, "max_score": 20},
    ])
    result = _fit_student_subject(grp)
    assert 0.0 <= result["predicted_next"] <= 100.0


# ---------------------------------------------------------------------------
# predict_all tests
# ---------------------------------------------------------------------------

def test_predict_all_empty():
    assert predict_all(pd.DataFrame()) == []


def test_predict_all_groups_correctly():
    """Each (student, subject) pair should produce one prediction row."""
    df = _make_df([
        {"student_id": "S1", "subject": "Physics", "test_date": "2026-08-01", "score": 14, "max_score": 20},
        {"student_id": "S1", "subject": "Physics", "test_date": "2026-08-15", "score": 16, "max_score": 20},
        {"student_id": "S1", "subject": "Chemistry", "test_date": "2026-08-01", "score": 12, "max_score": 20},
        {"student_id": "S2", "subject": "Physics", "test_date": "2026-08-01", "score": 10, "max_score": 20},
    ])
    results = predict_all(df)
    assert len(results) == 3  # (S1,Physics), (S1,Chemistry), (S2,Physics)
    keys = {(r["student_code"], r["subject"]) for r in results}
    assert ("S1", "Physics") in keys
    assert ("S1", "Chemistry") in keys
    assert ("S2", "Physics") in keys


def test_predict_all_declining_sorted_first():
    """Declining trends should appear before improving ones in the output."""
    df = _make_df([
        # Declining
        {"student_id": "S1", "subject": "Maths", "test_date": "2026-08-01", "score": 18, "max_score": 20},
        {"student_id": "S1", "subject": "Maths", "test_date": "2026-08-15", "score": 12, "max_score": 20},
        {"student_id": "S1", "subject": "Maths", "test_date": "2026-09-01", "score": 6, "max_score": 20},
        # Improving
        {"student_id": "S2", "subject": "Biology", "test_date": "2026-08-01", "score": 10, "max_score": 20},
        {"student_id": "S2", "subject": "Biology", "test_date": "2026-08-15", "score": 15, "max_score": 20},
        {"student_id": "S2", "subject": "Biology", "test_date": "2026-09-01", "score": 19, "max_score": 20},
    ])
    results = predict_all(df)
    trends = [r["trend"] for r in results]
    assert trends[0] == "declining"
    assert trends[-1] == "improving"
