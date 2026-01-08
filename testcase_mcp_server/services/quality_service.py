# testcase_mcp_server/services/quality_service.py
from __future__ import annotations

from typing import Dict, List, Tuple, Any
from collections import defaultdict

# Central weights/config – tweak per org needs
QUALITY_CONFIG: Dict[str, Any] = {
    "weights": {
        "trace": 20,          # requirement_id present
        "steps": 20,          # 5–8 steps sweet spot
        "imperative": 20,     # imperative voice
        "expected": 15,       # non-empty expected
        "placeholders": 10,   # penalty budget for placeholders
        "alignment": 10,      # lexical alignment with requirement text
        "single_action": 5,   # avoid many compound “and/then” in steps
    },
    "steps": {
        "min": 5,
        "max": 8,
    },
    "penalties": {
        "placeholder_each": 2,  # subtract per placeholder hit, bounded by weights["placeholders"]
        "compound_each": 1,      # subtract per compound conjunction hit, bounded by weights["single_action"]
    },
    "imperative_verbs_hint": (
        "click,select,enter,fill,choose,open,go,navigate,verify,assert,check,"
        "submit,press,type,upload,save,confirm,toggle,enable,disable,add,remove"
    ).split(","),
}

# ---------- small utils ----------

def _get(key: str):
    """
    Return a getter that accepts (obj, default=None).
    Works for dict-like and attr-like inputs.
    """
    return lambda obj, default=None: (obj.get(key, default) if isinstance(obj, dict) else getattr(obj, key, default))

def _safe_list(x: Any) -> List[str]:
    if not x:
        return []
    if isinstance(x, list):
        return [str(i) for i in x]
    # allow newline-joined strings
    s = str(x)
    return [ln for ln in s.splitlines() if ln.strip()]

def _count_placeholders(text: str) -> int:
    # very light heuristic: <...>, {…}, [...] occurrences
    import re
    return len(re.findall(r"<[^>]+>|{[^}]+}|\[[^\]]+\]", text or ""))

def _count_compound(step: str) -> int:
    # count obvious compound connectors
    import re
    return len(re.findall(r"\b(and|then|,)\b", (step or "").lower()))

def _token_overlap(a: str, b: str) -> float:
    a_set = {t for t in (a or "").lower().split() if t.isalpha()}
    b_set = {t for t in (b or "").lower().split() if t.isalpha()}
    if not a_set or not b_set:
        return 0.0
    inter = len(a_set & b_set)
    base = min(len(a_set), len(b_set))
    return inter / base

# ---------- individual scorers ----------

def _step_count_score(n_steps: int) -> Tuple[int, List[str]]:
    w = QUALITY_CONFIG["weights"]["steps"]
    lo = QUALITY_CONFIG["steps"]["min"]
    hi = QUALITY_CONFIG["steps"]["max"]
    flags = []
    if n_steps == 0:
        flags.append("no_steps")
        return 0, flags
    if lo <= n_steps <= hi:
        return w, flags
    # linear drop-off outside band
    delta = min(abs(n_steps - lo), abs(n_steps - hi))
    score = max(0, w - 3 * delta)
    flags.append("step_count_out_of_band")
    return score, flags

def _imperative_score(steps: List[str]) -> Tuple[int, List[str]]:
    w = QUALITY_CONFIG["weights"]["imperative"]
    verbs = set(QUALITY_CONFIG["imperative_verbs_hint"])
    if not steps:
        return 0, ["no_steps_for_imperative"]
    imperative_like = 0
    for s in steps:
        first = (s or "").strip().split()[:1]
        imperative_like += 1 if first and first[0].lower().rstrip(":") in verbs else 0
    ratio = imperative_like / max(1, len(steps))
    return int(round(w * ratio)), ([] if ratio >= 0.6 else ["few_imperative_steps"])

def _expected_score(expected: str) -> Tuple[int, List[str]]:
    w = QUALITY_CONFIG["weights"]["expected"]
    if not (expected or "").strip():
        return 0, ["missing_expected"]
    return w, []

def _placeholders_score(full_text: str) -> Tuple[int, List[str]]:
    w = QUALITY_CONFIG["weights"]["placeholders"]
    pen_each = QUALITY_CONFIG["penalties"]["placeholder_each"]
    hits = _count_placeholders(full_text)
    penalty = min(w, hits * pen_each)
    score = max(0, w - penalty)
    return score, (["placeholders_found"] if hits else [])

def _scenario_align_score(req_text: str, scenario_text: str, steps: List[str]) -> Tuple[int, List[str]]:
    w = QUALITY_CONFIG["weights"]["alignment"]
    corpus = " ".join([scenario_text or ""] + steps)
    ov = _token_overlap(req_text, corpus)
    return int(round(w * ov)), ([] if ov >= 0.5 else ["low_alignment"])

def _single_action_score(steps: List[str]) -> Tuple[int, List[str]]:
    w = QUALITY_CONFIG["weights"]["single_action"]
    pen_each = QUALITY_CONFIG["penalties"]["compound_each"]
    if not steps:
        return 0, ["no_steps_for_single_action"]
    compounds = sum(_count_compound(s) for s in steps)
    penalty = min(w, compounds * pen_each)
    score = max(0, w - penalty)
    return score, (["compound_steps_detected"] if compounds else [])


# ---------- public API ----------

def compute_quality(testcases: List[Dict[str, Any]], requirements_by_id: Dict[str, str]) -> Dict[str, Any]:
    """
    testcases: list of dicts with keys:
      - id, requirement_id, title, description, steps (list[str]), expected, scenario (opt)
    requirements_by_id: { "R1": "… requirement text …", ... }
    """
    get = _get
    per_tc: List[Dict[str, Any]] = []
    by_req = defaultdict(list)

    for tc in (testcases or []):
        tc_id   = get("id")(tc, "")
        req_id  = get("requirement_id")(tc, "")
        title   = get("title")(tc, "")
        steps   = _safe_list(get("steps")(tc, []))
        expected= get("expected")(tc, "")
        scen    = get("scenario")(tc, title)
        req_txt = requirements_by_id.get(req_id, "")

        flags: List[str] = []

        s_trace = QUALITY_CONFIG["weights"]["trace"] if req_id else 0
        if not req_id:
            flags.append("missing_requirement_id")

        s_steps, f1 = _step_count_score(len(steps))
        s_imp,  f2  = _imperative_score(steps)
        s_exp,  f3  = _expected_score(expected)
        s_ph,   f4  = _placeholders_score(" ".join([title] + steps + [expected]))
        s_align, f5 = _scenario_align_score(req_txt, scen, steps)
        s_single, f6= _single_action_score(steps)

        flags += f1 + f2 + f3 + f4 + f5 + f6

        overall = min(
            100,
            s_trace + s_steps + s_imp + s_exp + s_ph + s_align + s_single
        )

        per_tc.append({
            "testcase_id": tc_id,
            "requirement_id": req_id,
            "overall": overall,
            "breakdown": {
                "trace": s_trace,
                "steps": s_steps,
                "imperative": s_imp,
                "expected": s_exp,
                "placeholders": s_ph,
                "alignment": s_align,
                "single_action": s_single,
            },
            "flags": sorted(set(flags)),
        })
        if req_id:
            by_req[req_id].append(overall)

    all_scores = [x["overall"] for x in per_tc]
    avg_score = round(sum(all_scores) / len(all_scores)) if all_scores else 0
    bins = [0] * 10
    for s in all_scores:
        bins[min(9, s // 10)] += 1

    summary = {
        "avg_score": avg_score,
        "distribution": bins,
        "by_requirement": {k: round(sum(v)/len(v)) for k, v in by_req.items()} if by_req else {},
    }

    return {
        "per_testcase": per_tc,
        "summary": summary,
    }
