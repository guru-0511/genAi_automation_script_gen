# testcase_mcp_server/services/export_service.py
import io
import json
from typing import Any, Dict, List, Optional

import pandas as pd

TESTCASE_HEADERS = [
    "Key", "Version", "Title", "Description",
    "Pre-condition", "Datasets/Examples", "BDD Keyword", "Steps", "Data",
    "Expected Result", "Folder", "Requirements", "Owner", "Priority",
    "Status", "Type", "Release", "Component", "Estimated Effort(in mins)",
    "Tags", "Automation Status", "Automation Owner", "Automation Key",
]

def _fmt_list(items: Any) -> str:
    if not items:
        return ""
    if isinstance(items, list):
        return "\n".join(f"• {str(x)}" for x in items)
    return str(items)

def _fmt_steps(steps: Any) -> str:
    if not steps:
        return ""
    if isinstance(steps, str):
        return steps
    if isinstance(steps, list):
        out: List[str] = []
        for i, s in enumerate(steps, start=1):
            if isinstance(s, dict):
                step = (s.get("step") or "").strip()
                expected = s.get("expected")
                if expected:
                    out.append(f"{i}. {step} ⇒ Expected: {expected}")
                else:
                    out.append(f"{i}. {step}")
            else:
                out.append(f"{i}. {str(s)}")
        return "\n".join(out)
    return str(steps)

def _fmt_default_data(d: Any) -> str:
    if not d:
        return ""
    if isinstance(d, str):
        return d
    try:
        return json.dumps(d, ensure_ascii=False, separators=(", ", ": "), sort_keys=True)
    except Exception:
        return str(d)

def _to_csv_list(val: Any) -> str:
    if val is None:
        return ""
    if isinstance(val, list):
        return ", ".join(map(str, val))
    return str(val)

def build_df_for_testcases(
    tcs: List[Dict[str, Any]],
    defaults: Optional[Dict[str, Any]] = None,
) -> pd.DataFrame:
    d = {
        "version": "",
        "precondition": "",
        "datasets": "",
        "bdd_keyword": "",
        "folder": "",
        "owner": "",
        "status": "P",
        "type": "Functional",
        "release": "",
        "component": "",
        "estimated_effort_mins": "",
        "priority": "High",
        "automation_status": "Not Automated",
        "automation_owner": "",
    }
    if isinstance(defaults, dict):
        d.update(defaults)

    rows: List[Dict[str, Any]] = []
    for idx, tc in enumerate(tcs or [], start=1):
        if not isinstance(tc, dict):
            continue

        key          = tc.get("id") or tc.get("key") or f"TC-{idx:03d}"
        title        = tc.get("title") or tc.get("name") or ""
        description  = tc.get("description") or ""
        precond      = _fmt_list(tc.get("preconditions") or d["precondition"])
        datasets     = d["datasets"]
        bdd_kw       = d["bdd_keyword"]
        steps_cell   = _fmt_steps(tc.get("steps"))
        data_cell    = _fmt_default_data(tc.get("default_data") or tc.get("data") or {})
        expected_res = tc.get("expected") or ""
        folder       = d["folder"]
        requirements = tc.get("requirement_id") or tc.get("requirements") or ""
        owner        = d["owner"]
        priority     = tc.get("priority") or d["priority"]
        status       = d["status"]
        tc_type      = d["type"]  # force Functional; ignore positive/negative from generator
        release      = d["release"]
        component    = tc.get("component") or d["component"]
        est_effort   = tc.get("estimated_effort_mins") or tc.get("estimated_minutes") or d["estimated_effort_mins"]
        tags_csv     = _to_csv_list(tc.get("tags"))
        auto_status  = tc.get("automation_status", d["automation_status"])
        auto_owner   = tc.get("automation_owner", d["automation_owner"])
        auto_key     = tc.get("automation_key", "")

        rows.append({
            "Key": key,
            "Version": d["version"],
            "Title": title,
            "Description": description,
            "Pre-condition": precond,
            "Datasets/Examples": datasets,
            "BDD Keyword": bdd_kw,
            "Steps": steps_cell,
            "Data": data_cell,
            "Expected Result": expected_res,
            "Folder": folder,
            "Requirements": requirements,
            "Owner": owner,
            "Priority": priority,
            "Status": status,
            "Type": tc_type,
            "Release": release,
            "Component": component,
            "Estimated Effort(in mins)": est_effort,
            "Tags": tags_csv,
            "Automation Status": auto_status,
            "Automation Owner": auto_owner,
            "Automation Key": auto_key,
        })

    df = pd.DataFrame(rows, columns=TESTCASE_HEADERS)
    for col in ["Pre-condition", "Steps", "Data", "Description", "Expected Result", "Title"]:
        if col in df.columns:
            df[col] = df[col].astype(str)
    return df

def dataframe_to_csv_bytes(df: pd.DataFrame) -> bytes:
    buf = io.StringIO()
    df.to_csv(buf, index=False)
    return buf.getvalue().encode("utf-8")

def dataframe_to_xlsx_bytes(df: pd.DataFrame) -> bytes:
    bio = io.BytesIO()
    with pd.ExcelWriter(bio, engine="openpyxl") as xw:
        df.to_excel(xw, index=False, sheet_name="TestCases")
    bio.seek(0)
    return bio.read()
