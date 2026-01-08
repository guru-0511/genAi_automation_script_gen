import json
import pandas as pd
from typing import Any, Dict, List, Optional

# ✅ One canonical header list for UI + export
TESTCASE_HEADERS = [
    "S.No", "Key", "Version", "Title", "Description",
    "Pre-condition", "Datasets/Examples", "BDD Keyword", "Steps", "Data",
    "Expected Result", "Folder", "Requirements", "Owner", "Priority",
    "Status", "Type", "Release", "Component", "Estimated Effort(in mins)",
    "Tags", "Automation Status", "Automation Owner", "Automation Key",
]

# -------- Helpers --------
def _fmt_preconditions(items):
    if not items:
        return ""
    return "\n".join(f"• {x}" for x in items)


def _fmt_steps(steps):
    if not steps:
        return ""
    out = []
    for i, s in enumerate(steps, start=1):
        if isinstance(s, dict):
            step = (s.get("step") or str(s.get("action") or "")).strip()
            expected = (s.get("expected") or "").strip()
            if expected:
                out.append(f"{i}. {step} ⇒ Expected: {expected}")
            else:
                out.append(f"{i}. {step}")
        else:
            out.append(f"{i}. {str(s)}")
    return "\n".join(out)

def _fmt_default_data(d):
    if not d:
        return ""
    return json.dumps(d, ensure_ascii=False, separators=(", ", ": "), sort_keys=True)

def _to_csv_list(val: Any) -> str:
    if val is None:
        return ""
    if isinstance(val, list):
        return ", ".join(map(str, val))
    return str(val)

# -------- Main builder --------
def df_testcases(
    tcs: List[Dict[str, Any]],
    defaults: Optional[Dict[str, Any]] = None,
) -> pd.DataFrame:
    """
    Build a DataFrame with TESTCASE_HEADERS for both UI + export.

    Supports TWO shapes:
      1) Preformatted rows (already using TESTCASE_HEADERS) → pass-through.
      2) Raw rows (id/title/description/steps/preconditions/default_data/expected/requirement_id/...) → map to headers.
    """
    # --- Case 1: preformatted rows (already have our headers) ---
    if tcs and isinstance(tcs[0], dict) and any("Pre-condition" in r for r in tcs):
        # normalize: ensure every header exists and is a string
        rows = []
        for r in tcs:
            out = {h: r.get(h, "") for h in TESTCASE_HEADERS if h != "S.No"}
            # force str for long/texty fields so they render
            for col in ["Description", "Pre-condition", "Datasets/Examples", "Steps", "Data", "Expected Result", "Tags"]:
                if col in out and out[col] is None:
                    out[col] = ""
                if isinstance(out.get(col), (list, dict)):
                    out[col] = json.dumps(out[col], ensure_ascii=False, separators=(", ", ": "))
                else:
                    out[col] = str(out[col])
            rows.append(out)
        
        df = pd.DataFrame(rows)
        # add S.No only if missing
        if "S.No" not in df.columns:
            df.insert(0, "S.No", range(1, len(df) + 1))
        else:
            # ensure it’s the first column
            sno = df.pop("S.No")
            df.insert(0, "S.No", sno)

        # force final column order; create empty strings for any missing cols
        df = df.reindex(columns=TESTCASE_HEADERS, fill_value="")
        return df

    # --- Case 2: raw rows (map into our headers) ---
    d = {
        "version": "",              # always empty (your spec)
        "precondition": "",
        "datasets": "",
        "bdd_keyword": "",
        "folder": "",
        "owner": "",
        "priority": "High",         # default unless testcase provides
        "status": "P",              # always P
        "type": "",                 # leave blank unless testcase provides
        "release": "",
        "estimated_effort_mins": "",
        "automation_status": "Not Automated",
        "automation_owner": "",
    }
    if isinstance(defaults, dict):
        d.update(defaults)

    def _fmt_preconditions(items):
        if not items: return ""
        return "\n".join(f"• {x}" for x in items)

    def _fmt_steps(steps):
        if not steps: return ""
        out = []
        for i, s in enumerate(steps, start=1):
            if isinstance(s, dict):
                step = (s.get("step") or s.get("action") or "").strip()
                expected = (s.get("expected") or "").strip()
                out.append(f"{i}. {step}" + (f" ⇒ Expected: {expected}" if expected else ""))
            else:
                out.append(f"{i}. {str(s)}")
        return "\n".join(out)

    def _fmt_default_data(dct):
        if not dct: return ""
        return json.dumps(dct, ensure_ascii=False, separators=(", ", ": "), sort_keys=True)

    def _to_csv_list(val: Any) -> str:
        if val is None: return ""
        if isinstance(val, list): return ", ".join(map(str, val))
        return str(val)

    rows: List[Dict[str, Any]] = []
    for idx, tc in enumerate(tcs, start=1):
        if not isinstance(tc, dict):
            continue

        key          = tc.get("id") or tc.get("key") or f"TC-{idx:03d}"
        title        = tc.get("title") or tc.get("name") or ""
        description  = tc.get("description") or ""

        preconditions_cell = _fmt_preconditions(tc.get("preconditions") or []) or d["precondition"]
        default_data_cell  = _fmt_default_data(tc.get("default_data") or {}) or d["datasets"]
        steps_cell         = _fmt_steps(tc.get("steps"))
        expected_res       = tc.get("expected") or ""
        requirements       = tc.get("requirement_id") or tc.get("requirements") or ""
        tc_type            = tc.get("type") or d["type"]
        priority           = tc.get("priority") or d["priority"]
        component          = tc.get("component") or ""
        tags_csv           = _to_csv_list(tc.get("tags"))

        automation_status  = tc.get("automation_status", d["automation_status"])
        automation_owner   = tc.get("automation_owner", d["automation_owner"])
        automation_key     = tc.get("automation_key", "")

        est_effort = (
            tc.get("estimated_effort_mins")
            or tc.get("estimated_minutes")
            or d["estimated_effort_mins"]
        )

        rows.append({
            "Key": key,
            "Version": d["version"],
            "Title": title,
            "Description": str(description),
            "Pre-condition": preconditions_cell,
            "Datasets/Examples": default_data_cell,
            "BDD Keyword": d["bdd_keyword"],
            "Steps": steps_cell,
            "Data": default_data_cell,
            "Expected Result": expected_res,
            "Folder": d["folder"],
            "Requirements": requirements,
            "Owner": d["owner"],
            "Priority": priority,
            "Status": d["status"],
            "Type": tc_type,
            "Release": d["release"],
            "Component": component,
            "Estimated Effort(in mins)": est_effort,
            "Tags": tags_csv,
            "Automation Status": automation_status,
            "Automation Owner": automation_owner,
            "Automation Key": automation_key,
        })

    df = pd.DataFrame(rows)
    # add S.No only if missing
    if "S.No" not in df.columns:
        df.insert(0, "S.No", range(1, len(df) + 1))
    else:
        sno = df.pop("S.No")
        df.insert(0, "S.No", sno)

    df = df.reindex(columns=TESTCASE_HEADERS, fill_value="")
    return df

