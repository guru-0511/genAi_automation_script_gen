import pandas as pd
import altair as alt
import streamlit as st

def render_accuracy(payload: dict):
    """
    Renders the Accuracy page:
      - Average Test Accuracy (metric)
      - Accuracy Distribution chart (0–9 ... 90–99)
      - Per-testcase table (Score + Flags)
      - [Optional] Per-requirement averages in an expander
    """
    qual = (payload or {}).get("quality") or {}
    per_tc = qual.get("per_testcase") or []
    summary = qual.get("summary") or {}

    if not per_tc and not summary:
        st.info("No automatic accuracy scores available.")
        return

    # --- Header metrics and chart (same page) ---
    col1, col2 = st.columns([1, 2])

    with col1:
        avg = int(summary.get("avg_score", 0) or 0)
        st.metric("Average Test Accuracy", f"{avg} / 100")

    with col2:
        # normalize distribution to 10 buckets
        dist = summary.get("distribution") or []
        dist = (dist + [0] * (10 - len(dist)))[:10]
        df_hist = pd.DataFrame({
            "Bucket": [f"{i*10:02d}-{i*10+9:02d}" for i in range(10)],
            "Count": dist
        })
        chart = (
            alt.Chart(df_hist)
            .mark_bar()
            .encode(
                x=alt.X("Bucket:N", title="Score Bucket"),
                y=alt.Y("Count:Q", title="Test Cases"),
                tooltip=["Bucket:N", "Count:Q"],
            )
            .properties(height=220, title="Accuracy Distribution")
        )
        st.altair_chart(chart, use_container_width=True)

    # --- Optional: per-requirement averages ---
    by_req = summary.get("by_requirement") or {}
    if by_req:
        with st.expander("Per-Requirement Average Scores", expanded=False):
           rows = [
            {"S.No": i, "Requirement": k, "Avg Score": v}
            for i, (k, v) in enumerate(sorted(by_req.items()), start=1)
           ]
           df_req = pd.DataFrame(rows, columns=["S.No", "Requirement", "Avg Score"])
           st.dataframe(df_req, use_container_width=True, height=220, hide_index=True)

    # --- Per-testcase table ---
    if per_tc:
        rows = []
        for i, s in enumerate(per_tc, start=1):
            rows.append({
                "S.No": i,
                "Testcase ID": s.get("testcase_id", ""),
                "Requirement": s.get("requirement_id", ""),
                "Score": s.get("overall", 0),
                "Flags": ", ".join(s.get("flags", []) or []),
            })

        df_tc = pd.DataFrame(rows, columns=["S.No","Testcase ID","Requirement","Score","Flags"])
        # no .insert() needed, because S.No was added while building rows

        st.markdown("#### Per-Testcase Accuracy")
        st.dataframe(df_tc, use_container_width=True, height=360, hide_index=True)