import json, io, pandas as pd, streamlit as st
from frontend.utils.export import make_xlsx_bytes_accuracy

# Keep this in sync with your UI/export headers
TESTCASE_HEADERS = [
    "S.No", "Key", "Version", "Title", "Description",
    "Pre-condition", "Datasets/Examples", "BDD Keyword", "Steps", "Data",
    "Expected Result", "Folder", "Requirements", "Owner", "Priority",
    "Status", "Type", "Release", "Component", "Estimated Effort(in mins)",
    "Tags", "Automation Status", "Automation Owner", "Automation Key",
]

def _detect_shape(t: dict) -> str:
    """
    Return 'grid' if the row already uses TESTCASE_HEADERS keys,
    'legacy' if it uses the older shape (title/expected/preconditions/steps/default_data),
    otherwise 'unknown'.
    """
    if "Title" in t and "Expected Result" in t:
        return "grid"
    if "title" in t and "expected" in t:
        return "legacy"
    return "unknown"

def _legacy_to_grid(t: dict, key_fallback: str) -> dict:
    """
    Map the legacy testcase shape to the grid/Jira shape.
    """
    # Compose strings for fields that were lists/dicts
    preconditions = "\n".join(t.get("preconditions") or [])
    steps        = "\n".join(t.get("steps") or [])
    data_json    = json.dumps(t.get("default_data") or {}, ensure_ascii=False, separators=(", ", ": "))

    return {    
        "Key": t.get("id") or key_fallback,
        "Version": "",
        "Title": t.get("title", ""),
        "Description": t.get("description", ""),
        "Pre-condition": preconditions,
        "Datasets/Examples": "",          # if you want this same as Data, change to data_json
        "BDD Keyword": "",
        "Steps": steps,
        "Data": data_json,
        "Expected Result": t.get("expected", ""),
        "Folder": "",
        "Requirements": t.get("requirement_id", ""),
        "Owner": "",
        "Priority": "High",
        "Status": "P",
        "Type": "Functional",
        "Release": "",
        "Component": "",
        "Estimated Effort(in mins)": "",
        "Tags": "",
        "Automation Status": "Not Automated",
        "Automation Owner": "",
        "Automation Key": "",
    }

def make_testcases_csv_bytes(payload: dict) -> bytes:
    """
    Build a CSV for download from either:
      - grid-shape rows (already using TESTCASE_HEADERS), or
      - legacy rows (title/expected/preconditions/steps/default_data).
    """
    data = payload.get("payload") or payload.get("mcp_response") or payload
    tcs  = data.get("testcases") or data.get("manual_testcases") or []

    if not isinstance(tcs, list) or not tcs:
        # Always produce a valid CSV header so downloads work even when empty
        df_empty = pd.DataFrame(columns=TESTCASE_HEADERS)
        buf = io.StringIO()
        df_empty.to_csv(buf, index=False)
        return buf.getvalue().encode("utf-8")

    rows_grid = []
    for i, t in enumerate(tcs, start=1):
        shape = _detect_shape(t)
        if shape == "grid":
            # Normalize to ensure all headers exist (missing keys -> "")
            row = {h: t.get(h, "") for h in TESTCASE_HEADERS if h != "S.No"}
            rows_grid.append(row)
        elif shape == "legacy":
            rows_grid.append(_legacy_to_grid(t, key_fallback=f"TC{i}"))
        else:
            # Unknown row: do a minimal defensive mapping
            rows_grid.append(_legacy_to_grid(t, key_fallback=f"TC{i}"))

    # df = pd.DataFrame(rows_grid, columns=TESTCASE_HEADERS)
    df = pd.DataFrame(rows_grid)
    df.insert(0, "S.No", range(1, len(df) + 1))
    df = df.reindex(columns=TESTCASE_HEADERS, fill_value="")
    buf = io.StringIO()
    df.to_csv(buf, index=False)
    return buf.getvalue().encode("utf-8")

def render_downloads(payload: dict, filename_prefix: str ="generated"):
    data = payload.get("payload") or payload
    tcs = data.get("testcases") or data.get("manual_testcases") or []
    quality = data.get("quality") or {}
    trace = data.get("traceability_matrix") or []

    csv_bytes = make_testcases_csv_bytes({"payload": data})
    xlsx_bytes = make_xlsx_bytes_accuracy(testcases=tcs, quality=quality, trace=trace)

    col1, col2 = st.columns(2)
    with col1:
        st.download_button("⬇️ Download CSV",
            data=csv_bytes, file_name=f"{filename_prefix}_testcases.csv", mime="text/csv")
    with col2:
        st.download_button("⬇️ Download Excel (.xlsx)",
            data=xlsx_bytes, file_name=f"{filename_prefix}_testcases.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
