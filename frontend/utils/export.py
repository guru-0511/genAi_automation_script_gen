import json
from io import BytesIO
import pandas as pd
from frontend.utils.frames import df_testcases

def _autosize_columns(writer, sheet_name, df: pd.DataFrame, pad: int = 2):
    """Best-effort column autosize (xlsxwriter only)."""
    try:
        ws = writer.sheets[sheet_name]
        for i, col in enumerate(df.columns):
            # longest of header or any cell (stringified)
            max_len = max(
                len(str(col)),
                *(len(str(x)) for x in df[col].astype(str).values)
            )
            ws.set_column(i, i, min(max_len + pad, 80))
    except Exception:
        pass

def make_xlsx_bytes_accuracy(testcases: list, quality: dict, trace: list) -> bytes:
    """
    Builds an .xlsx with sheets:
    - TestCases
    - Test Accuracy (avg metric, distribution chart, tables)
    """
    output = BytesIO()

    # --- Test cases (grid) ---
    df_tc = df_testcases(testcases) 

    # --- Accuracy dataframes (defensive defaults) ---
    quality = quality or {}
    per_tc = quality.get("per_testcase") or []
    summary = quality.get("summary") or {}

    # Per-testcase table (with S.No and no index)
    rows_ptc = [{
        "S.No": i,
        "Testcase ID": s.get("testcase_id", ""),
        "Requirement ID": s.get("requirement_id", ""),
        "Accuracy Score": s.get("overall", ""),
        "Flags": ", ".join(s.get("flags") or []),
    } for i, s in enumerate(per_tc, start=1)]
    df_acc_tc = pd.DataFrame(rows_ptc, columns=["S.No", "Testcase ID", "Requirement ID", "Accuracy Score", "Flags"])
    
    # Histogram table (full 10 buckets, padded if needed)
    buckets = [f"{i*10:02d}-{i*10+9:02d}" for i in range(10)]
    dist    = list(summary.get("distribution") or [])
    dist    = dist[:10] + [0] * (10 - len(dist))
    df_acc_hist = pd.DataFrame({"Bucket": buckets, "Count": dist})

    # Per-requirement averages (optional)
    by_req = summary.get("by_requirement") or {}
    rows_req = [{"S.No": i, "Requirement": k, "Avg Score": v}
                for i, (k, v) in enumerate(sorted(by_req.items()), start=1)]
    df_acc_req = pd.DataFrame(rows_req, columns=["S.No", "Requirement", "Avg Score"])

    # Average score (number only; we’ll show it big)
    avg_score = int(summary.get("avg_score", 0))

    # --- Write workbook ---
    output = BytesIO()
    with pd.ExcelWriter(output, engine="xlsxwriter") as writer:
        # Sheet 1: TestCases
        df_tc.to_excel(writer, index=False, sheet_name="TestCases")

        # Sheet 2: Test Accuracy
        sheet_acc = "Test Accuracy"
        ws_acc = writer.book.add_worksheet(sheet_acc)
        writer.sheets[sheet_acc] = ws_acc
        wb = writer.book

        # Formats
        bold = wb.add_format({"bold": True})
        big  = wb.add_format({"bold": True, "font_size": 24})
        hdr  = wb.add_format({"bold": True, "bg_color": "#F2F2F2", "border": 1})
        cell = wb.add_format({"border": 1})

        # Layout cursor (row-major, left aligned)
        r = 0

        # 1) Average Test Accuracy — big number
        ws_acc.write(r, 0, "Average Test Accuracy", bold)
        ws_acc.write(r, 1, f"{avg_score} / 100", big)
        r += 2  # leave a spacer row

        # 2) Accuracy Distribution table (headers + data)
        ws_acc.write(r, 0, "Accuracy Distribution", bold)
        r += 1
        # Write table headers
        ws_acc.write_row(r, 0, list(df_acc_hist.columns), hdr)
        # Write table rows
        for i in range(len(df_acc_hist)):
            ws_acc.write(r + 1 + i, 0, df_acc_hist.iloc[i, 0], cell)  # Bucket
            ws_acc.write(r + 1 + i, 1, df_acc_hist.iloc[i, 1], cell)  # Count
        # Build chart from this dynamic range
        n_hist = len(df_acc_hist)
        if n_hist > 0:
            chart = wb.add_chart({"type": "column"})
            # categories: rows r+1 .. r+n_hist, col 0 (Bucket)
            # values:     rows r+1 .. r+n_hist, col 1 (Count)
            chart.add_series({
                "name":       "Count",
                "categories": [sheet_acc, r + 1, 0, r + n_hist, 0],
                "values":     [sheet_acc, r + 1, 1, r + n_hist, 1],
                "data_labels": {"value": True},
            })
            chart.set_title({"name": "Accuracy Distribution"})
            chart.set_x_axis({"name": "Score Bucket"})
            chart.set_y_axis({"name": "Test Cases"})
            chart.set_legend({"position": "none"})
            # Insert chart to the right of the table
            ws_acc.insert_chart(r, 3, chart, {"x_scale": 1.3, "y_scale": 1.2})
        r += (1 + n_hist + 2)  # header + rows + spacer

        # 3) Per-Requirement Average Scores (optional)
        if not df_acc_req.empty:
            ws_acc.write(r, 0, "Per-Requirement Average Scores", bold)
            r += 1
            ws_acc.write_row(r, 0, list(df_acc_req.columns), hdr)
            for i in range(len(df_acc_req)):
                ws_acc.write_row(r + 1 + i, 0, list(df_acc_req.iloc[i]), cell)
            r += (1 + len(df_acc_req) + 2)  # header + rows + spacer

        # 4) Per-Testcase Accuracy
        ws_acc.write(r, 0, "Per-Testcase Accuracy", bold)
        r += 1
        ws_acc.write_row(r, 0, list(df_acc_tc.columns), hdr)
        for i in range(len(df_acc_tc)):
            ws_acc.write_row(r + 1 + i, 0, list(df_acc_tc.iloc[i]), cell)
        # (no need to update r further; this is last block)

        # Optional col widths for readability
        ws_acc.set_column(0, 0, 22)  # left labels
        ws_acc.set_column(1, 1, 18)  # number / buckets
        ws_acc.set_column(2, 2, 12)  # "/ 100"
        ws_acc.set_column(3, 6, 22)  # chart area & later table cols

    return output.getvalue()

