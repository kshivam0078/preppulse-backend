"""
PrepPulse Streamlit Dashboard

Login flow:
  1. User lands on the page — session_state has no token.
  2. Login form calls POST /auth/token on the FastAPI backend.
  3. On success the JWT is stored in st.session_state["token"].
  4. Every subsequent API call sends Authorization: Bearer <token>.
  5. Logout clears the session and reruns the page.

Sections after login:
  A. KPI metrics row
  B. Subject-wise performance (bar chart)
  C. Score distribution (histogram)
  D. Performance trend (line chart)
  E. Weak topics table
  F. ML Prediction — predicted next score per (student, subject)
  G. Raw validated records
"""

import sys
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parents[1]))

import streamlit as st
import pandas as pd
import plotly.express as px
import httpx

from backend.analytics import validate_assessments, kpis, subject_summary, weak_topics, trend_summary
from backend.prediction import predict_all

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------
API_BASE = "http://127.0.0.1:8000"   # FastAPI backend URL

st.set_page_config(page_title="PrepPulse", page_icon="📊", layout="wide")
st.markdown(
    """
    <style>
      .block-container { padding-top: 1.5rem; max-width: 1400px }
      [data-testid="stMetric"] {
        background: #fff; border: 1px solid #e8edf3;
        padding: 14px; border-radius: 12px;
      }
    </style>
    """,
    unsafe_allow_html=True,
)


# ---------------------------------------------------------------------------
# Helper — call FastAPI with the stored token
# ---------------------------------------------------------------------------
def api_get(path: str) -> dict | list | None:
    """GET /path with the current JWT.  Returns None on auth failure."""
    token = st.session_state.get("token")
    if not token:
        return None
    try:
        r = httpx.get(f"{API_BASE}{path}", headers={"Authorization": f"Bearer {token}"}, timeout=10)
        if r.status_code == 401:
            st.session_state.clear()
            st.rerun()
        r.raise_for_status()
        return r.json()
    except httpx.RequestError:
        return None


# ---------------------------------------------------------------------------
# Login page — shown when no token in session
# ---------------------------------------------------------------------------
def show_login():
    st.title("🟠 PrepPulse")
    st.caption("Cloud-Integrated Student Performance Prediction & Preparation Analytics")
    st.divider()

    col, _ = st.columns([1, 2])
    with col:
        st.subheader("Sign in")
        with st.form("login_form"):
            email = st.text_input("Email", placeholder="admin@preppulse.local")
            password = st.text_input("Password", type="password")
            submitted = st.form_submit_button("Login", use_container_width=True)

        if submitted:
            if not email or not password:
                st.error("Enter both email and password.")
                return
            try:
                # OAuth2 password flow: credentials sent as form-data, not JSON
                r = httpx.post(
                    f"{API_BASE}/auth/token",
                    data={"username": email, "password": password},
                    timeout=10,
                )
                if r.status_code == 200:
                    data = r.json()
                    st.session_state["token"] = data["access_token"]
                    st.session_state["email"] = email
                    st.rerun()
                elif r.status_code == 401:
                    st.error("Incorrect email or password.")
                elif r.status_code == 429:
                    st.error("Too many login attempts. Wait a minute and try again.")
                else:
                    st.error(f"Login failed (HTTP {r.status_code}).")
            except httpx.RequestError:
                st.warning(
                    "Cannot reach the API server. "
                    "Make sure the FastAPI backend is running on port 8000."
                )

    with st.expander("Demo credentials"):
        st.code("Admin:   admin@preppulse.local   /  PrepPulse@Admin2026")
        st.code("Teacher: teacher@preppulse.local /  PrepPulse@Teacher2026")


# ---------------------------------------------------------------------------
# Main dashboard — shown after login
# ---------------------------------------------------------------------------
def show_dashboard():
    # Sidebar
    with st.sidebar:
        st.header("Data workspace")
        st.write(f"Logged in as **{st.session_state.get('email', '')}**")
        if st.button("Logout", use_container_width=True):
            st.session_state.clear()
            st.rerun()
        st.divider()
        src = st.radio("Data source", ["Sample dataset", "Upload CSV", "Live database"])
        threshold = st.slider("Weak-topic threshold (%)", 20, 90, 60, 5)
        st.download_button(
            "Download CSV template",
            "student_id,test_date,exam,subject,topic,score,max_score,test_name,attempt_no\n",
            "preppulse_template.csv",
            "text/csv",
            use_container_width=True,
        )

    st.title("🟠 PrepPulse")
    st.caption("Cloud-Integrated Student Performance Prediction & Preparation Analytics")

    # ------------------------------------------------------------------
    # Load data
    # ------------------------------------------------------------------
    if src == "Sample dataset":
        raw = pd.read_csv(Path(__file__).resolve().parents[1] / "data" / "sample_assessments.csv")

    elif src == "Upload CSV":
        f = st.file_uploader("Upload assessment CSV", type=["csv"])
        if f is None:
            st.info("Upload a CSV or choose another data source.")
            st.stop()
        try:
            raw = pd.read_csv(f)
        except Exception as e:
            st.error(f"CSV read error: {e}")
            st.stop()

    else:  # Live database via API
        with st.spinner("Loading from database…"):
            rows = api_get("/assessments")
        if rows is None:
            st.error("Could not load data from API. Is the backend running?")
            st.stop()
        if not rows:
            st.info("No assessment records in the database yet.")
            st.stop()
        raw = pd.DataFrame(rows).rename(columns={"student_code": "student_id"})

    # ------------------------------------------------------------------
    # Validate
    # ------------------------------------------------------------------
    df, errors = validate_assessments(raw)
    if errors:
        st.error("Data validation failed")
        for e in errors:
            st.write("• " + e)
        st.stop()

    # ------------------------------------------------------------------
    # A. KPI row
    # ------------------------------------------------------------------
    m = kpis(df)
    a, b, c, d = st.columns(4)
    a.metric("Assessment records", m["records"])
    b.metric("Students", m["students"])
    c.metric("Average score", f'{m["avg_percentage"]:.1f}%')
    d.metric("Subjects", m["subjects"])
    st.divider()

    # ------------------------------------------------------------------
    # B + C. Charts
    # ------------------------------------------------------------------
    l, r = st.columns(2)
    with l:
        st.subheader("Subject-wise performance")
        ss = subject_summary(df)
        fig = px.bar(
            ss.sort_values("avg_percentage"),
            x="avg_percentage", y="subject", orientation="h",
            text="avg_percentage", range_x=[0, 100],
            color="avg_percentage",
            color_continuous_scale=["#f7b267", "#ff8f38", "#3cbeb0"],
        )
        fig.update_layout(height=350, xaxis_title="Average score (%)", yaxis_title="", coloraxis_showscale=False)
        st.plotly_chart(fig, use_container_width=True)

    with r:
        st.subheader("Score distribution")
        fig = px.histogram(df, x="percentage", nbins=12, color_discrete_sequence=["#ff8f38"])
        fig.update_layout(height=350, xaxis_title="Score (%)", yaxis_title="Attempts")
        st.plotly_chart(fig, use_container_width=True)

    # ------------------------------------------------------------------
    # D. Trend
    # ------------------------------------------------------------------
    st.subheader("Performance trend")
    tr = trend_summary(df)
    if len(tr) > 1:
        fig = px.line(tr, x="test_date", y="avg_percentage", markers=True)
        fig.update_traces(line_color="#ff8f38", marker_size=9)
        fig.update_layout(height=300, xaxis_title="Test date", yaxis_title="Average score (%)", yaxis_range=[0, 100])
        st.plotly_chart(fig, use_container_width=True)
    else:
        st.info("At least two test dates are needed for a trend.")

    # ------------------------------------------------------------------
    # E. Weak topics
    # ------------------------------------------------------------------
    st.subheader("Topics needing attention")
    w = weak_topics(df, threshold)
    if w.empty:
        st.info("No topics are below the selected threshold.")
    else:
        st.dataframe(w, use_container_width=True, hide_index=True)

    # ------------------------------------------------------------------
    # F. ML Prediction
    # ------------------------------------------------------------------
    st.divider()
    st.subheader("📈 Predicted next score — LinearRegression model")
    st.caption(
        "For each student–subject pair, a LinearRegression is trained on "
        "attempt number → percentage.  The slope tells how many % points the "
        "student gains (or loses) per additional test."
    )

    preds = predict_all(df)
    if preds:
        pred_df = pd.DataFrame(preds)

        # Colour-code trend for quick visual scan
        def colour_trend(val):
            colours = {"improving": "background-color:#d4edda", "declining": "background-color:#f8d7da", "stable": ""}
            return colours.get(val, "")

        display_cols = ["student_code", "subject", "attempts", "avg_percentage",
                        "last_score", "predicted_next", "slope", "r2", "trend"]
        styled = pred_df[display_cols].style.applymap(colour_trend, subset=["trend"])
        st.dataframe(styled, use_container_width=True, hide_index=True)

        # Mini bar chart — predicted vs last score
        fig = px.bar(
            pred_df.sort_values("predicted_next"),
            x="predicted_next", y="student_code",
            color="subject", orientation="h",
            barmode="group",
            title="Predicted next score by student and subject",
            range_x=[0, 100],
        )
        fig.update_layout(height=max(300, len(pred_df) * 28), xaxis_title="Predicted score (%)")
        st.plotly_chart(fig, use_container_width=True)
    else:
        st.info("No prediction data available.")

    with st.expander("How the prediction works"):
        st.markdown(
            """
**Model:** `sklearn.linear_model.LinearRegression`

**Features:** A single feature — `attempt_number` (1, 2, 3 …) ordered by test date.

**Target:** `percentage` = score / max_score × 100.

**Prediction:** The model predicts `percentage` for `attempt_number = last + 1`.

**Slope interpretation:**
- slope = +5 → student improves ~5 % per test on average
- slope = −3 → student is declining ~3 % per test

**R² score** measures how well the straight line fits the historical points
(1.0 = perfect fit; None when fewer than 3 data points).

**Why not a neural network?**  With only a handful of data points per student
a simple linear model is more interpretable and less prone to overfitting.
            """
        )

    # ------------------------------------------------------------------
    # G. Raw records
    # ------------------------------------------------------------------
    st.subheader("Validated assessment records")
    st.dataframe(df, use_container_width=True, hide_index=True)
    st.download_button(
        "Download validated data",
        df.to_csv(index=False).encode(),
        "preppulse_validated.csv",
        "text/csv",
    )


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------
if "token" not in st.session_state:
    show_login()
else:
    show_dashboard()
