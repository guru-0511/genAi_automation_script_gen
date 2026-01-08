# testcase_mcp_server/services/req2testcase_service.py
from __future__ import annotations

import json
import re
from typing import List, Optional
from dataclasses import dataclass

from mcp_core import models
from mcp_core.config import settings
from testcase_mcp_server.agent_executor import generate_with_llm
from testcase_mcp_server.services.req_normalize_unified import normalize_requirements_unified
from testcase_mcp_server.services.quality_service import compute_quality

# ---------------- Data shapes ---------------- #
@dataclass
class GeneratedCase:
    title: str
    description: str
    preconditions: List[str]
    steps: List[str]
    default_data: dict
    expected: str

FALLBACK_PRECONDS = [
    "Application is accessible.",
    "Valid test account or baseline data exist.",
]

# ---------------- Fallback ---------------- #
def _fallback_one(req: models.RequirementOut, idx: int) -> GeneratedCase:
    return GeneratedCase(
        title=f"{req.id}: Validate requirement",
        description=f"Verify system behavior for the requirement: {req.text[:200]}",
        preconditions=FALLBACK_PRECONDS.copy(),
        steps=[
            "Open the application.",
            "Navigate to the relevant page or module.",
            f"Perform actions implied by the requirement: {req.text[:80]}",
            "Observe UI and system responses.",
            "Record actual result and compare with expected outcome.",
        ],
        default_data={"example": "value"},
        expected="System behavior matches the requirement with no errors.",
    )

# ---------------- LLM ask ---------------- #
def _ask_llm_for_cases(req: models.RequirementOut, n: int, figma_link: Optional[str] = None) -> List[GeneratedCase]:
    """
    Ask the LLM for N test cases for this requirement.
    Return a list of GeneratedCase. Use robust JSON-only contract.
    """
    n = max(1, min(5, int(n or 1)))

    # Build the prompt with optional Figma context
    figma_context = ""
    if figma_link:
        figma_context = f"""
Design Reference: {figma_link}
Note: Consider the visual design and UI elements from the Figma link when creating test cases. Include steps that verify visual elements, layouts, interactions, and design specifications shown in the Figma design.
"""

    prompt = f"""
You are a senior QA engineer. Write {n} MANUAL test cases for the requirement below.

Requirement ID: {req.id}
Requirement Text: {req.text}
{figma_context}
Output STRICT JSON with this exact shape:

{{
  "testcases": [
    {{
      "title": "Concise title",
      "description": "1–2 sentence rationale/what we verify",
      "preconditions": ["pre-1","pre-2"],
      "steps": ["Step 1","Step 2","Step 3","Step 4","Step 5"],
      "default_data": {{"key":"value"}},
      "expected": "Single-sentence expected result"
    }}
  ]
}}

Rules:
- 5–8 clear, imperative steps (no placeholders like <selector>).
- Use realistic, generic data values.
- Do NOT invent features beyond the requirement text.
- If a Figma design link is provided, include test steps that verify visual elements, UI components, layouts, colors, spacing, and interactions shown in the design.
"""
    raw = generate_with_llm(prompt, system=settings.DEFAULT_SYSTEM_PROMPT, temperature=0.0)

    # Parse robustly
    cases: List[GeneratedCase] = []
    try:
        start, end = raw.find("{"), raw.rfind("}")
        obj = json.loads(raw[start:end+1] if start != -1 and end != -1 and end > start else raw)
        for item in obj.get("testcases", [])[:n]:
            cases.append(
                GeneratedCase(
                    title=(item.get("title") or "").strip()[:200] or f"{req.id}: Test",
                    description=(item.get("description") or "").strip()[:400],
                    preconditions=[p.strip() for p in (item.get("preconditions") or []) if str(p).strip()][:6] or FALLBACK_PRECONDS.copy(),
                    steps=[s.strip() for s in (item.get("steps") or []) if str(s).strip()][:8] or _fallback_one(req, 0).steps,
                    default_data={str(k): str(v) for k, v in (item.get("default_data") or {}).items()},
                    expected=(item.get("expected") or "").strip()[:400] or "Expected outcome observed.",
                )
            )
    except Exception:
        # All fallback
        cases = [_fallback_one(req, i) for i in range(n)]
    return cases or [_fallback_one(req, 0)]

# ---------------- UI row builder ---------------- #
def _to_ui_row(req: models.RequirementOut, case: GeneratedCase, idx: int) -> models.TestcaseRow:
    # Compose strings for grid/export columns
    steps_str = "\n".join(f"{i+1}. {s}" for i, s in enumerate(case.steps))
    pre_str   = "\n".join(f"• {p}" for p in (case.preconditions or []))
    data_str  = json.dumps(case.default_data, ensure_ascii=False, separators=(", ", ": "), sort_keys=True)

    # Your requested defaults: Status='P', Version empty, Priority fixed 'High', Type fixed 'Functional'
    defaults = {
        "Version": "",
        "Pre-condition": pre_str,
        "Datasets/Examples": "",
        "BDD Keyword": "",
        "Folder": "",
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

    return models.TestcaseRow(
        **{
            "Key": f"TC{idx}",
            "Version": defaults["Version"],
            "Title": case.title,
            "Description": case.description,
            "Pre-condition": defaults["Pre-condition"],
            "Datasets/Examples": defaults["Datasets/Examples"],
            "BDD Keyword": defaults["BDD Keyword"],
            "Steps": steps_str,
            "Data": data_str,
            "Expected Result": case.expected,
            "Folder": defaults["Folder"],
            "Requirements": req.id,
            "Owner": defaults["Owner"],
            "Priority": defaults["Priority"],
            "Status": defaults["Status"],
            "Type": defaults["Type"],
            "Release": defaults["Release"],
            "Component": defaults["Component"],
            "Estimated Effort(in mins)": defaults["Estimated Effort(in mins)"],
            "Tags": defaults["Tags"],
            "Automation Status": defaults["Automation Status"],
            "Automation Owner": defaults["Automation Owner"],
            "Automation Key": defaults["Automation Key"],
        }
    )

def _split_steps_cell(steps_cell: str) -> List[str]:
    """
    Convert the single multiline 'Steps' cell back into a list[str] for scoring.
    Strips leading numbering like '1. ' or '1) ' and empties.
    """
    import re
    if not steps_cell:
        return []
    out = []
    for ln in str(steps_cell).splitlines():
        s = ln.strip()
        if not s:
            continue
        s = re.sub(r"^\s*\d+[\.\)]\s*", "", s)  # remove leading list numbers
        if s:
            out.append(s)
    return out


# ---------------- Main entry ---------------- #
def reqs_to_manual(
    requirements_text: str,
    additional_requirements: List[str],
    source_hint: Optional[str] = None,
    tests_per_requirement: Optional[int] = None,
    strict_table_only: bool = False,
    figma_link: Optional[str] = None,
) -> models.Req2ManualResponse:
    # Normalize requirements consistently across all file types
    reqs = normalize_requirements_unified(
        text=requirements_text,
        additional=additional_requirements,
        source_hint=source_hint,  # <- pass through the hint you get from the UI
        strict_table_only=strict_table_only,
    )

    # Apply user override or fall back to config
    tpr = max(1, min(10, int(tests_per_requirement))) if tests_per_requirement else settings.TESTS_PER_REQUIREMENT

    print("[MCP] Parsed requirements:", [r.id for r in reqs])
    print("[MCP] Count:", len(reqs))
    if figma_link:
        print(f"[MCP] Using Figma link for design context: {figma_link}")

    rows: List[models.TestcaseRow] = []
    idx = 1

    for r in reqs:
        # cases = _ask_llm_for_cases(r, settings.TESTS_PER_REQUIREMENT)
        cases = _ask_llm_for_cases(r, tpr, figma_link)
        for c in cases:
            rows.append(_to_ui_row(r, c, idx))
            idx += 1

    # ---- De-duplicate generated test cases (Title + Expected + first 3 steps) ----
    def _norm(s: str) -> str:
        return " ".join(re.sub(r"[^a-z0-9\s]", " ", (s or "").lower()).split())

    def _first_k_steps(steps_cell: str, k: int = 3) -> str:
        lines = [ln.strip() for ln in str(steps_cell or "").splitlines() if ln.strip()]
        return "\n".join(lines[:k])

    _seen = set()
    _unique = []
    for row in rows:
        title = getattr(row, "title", "")
        expected = getattr(row, "expected", getattr(row, "expected_result", ""))
        steps = getattr(row, "steps", "")
        key = (_norm(title), _norm(expected), _norm(_first_k_steps(steps)))
        if key in _seen:
            continue
        _seen.add(key)
        _unique.append(row)
    rows = _unique

    # ---------- Build quality block ----------
    # Map requirement id -> text (for alignment scoring)
    req_map = {r.id: r.text for r in reqs}

    # Convert UI rows into minimal dicts expected by compute_quality()
    cases_for_quality = []
    for row in rows:
        # NOTE: your TestcaseRow model fields are snake_case internally;
        # but we’re accessing via attribute since FastAPI pydantic models allow it.
        # If you have dicts instead, change to row["Key"] etc.
        cases_for_quality.append({
            "id": getattr(row, "key", None) or "NA",
            "requirement_id": getattr(row, "requirements", None) or "",
            "title": getattr(row, "title", "") or "",
            "steps": _split_steps_cell(getattr(row, "steps", "") or ""),
            "expected": getattr(row, "expected_result", "") or "",
            # optional free-text “scenario” – fall back to title
            "scenario": getattr(row, "description", "") or getattr(row, "title", ""),
        })

    quality = compute_quality(testcases=cases_for_quality, requirements_by_id=req_map)
    avg = quality.get("summary", {}).get("avg_score", 0)
    messages = [
        f"Generated {len(rows)} test case rows from {len(reqs)} requirement(s).",
        f"Mode: {'LLM' if (settings.REFINEMENT_ENABLED and not settings.FORCE_FALLBACK and (settings.OPENAI_API_KEY or '')) else 'Deterministic Fallback'}",
        f"Accuracy avg: {avg} (TCs={len(rows)})",
    ]
    # ---------- end quality ----------

    return models.Req2ManualResponse(
        requirements=reqs,
        testcases=rows,
        iteration=1,
        messages_for_user=messages,
        quality=quality,   # <-- THIS is what your UI expects
    )