from __future__ import annotations
from typing import Any, Dict, List


def normalize_agent_payload(result: Dict[str, Any]) -> Dict[str, Any]:
    """
    Normalize various agent response shapes to a single payload dict the UI can rely on.

    Expected common shapes:
    - { "mcp_response": { requirements, testcases, traceability_matrix, quality, messages_for_user, ... } }
    - { requirements, testcases, traceability_matrix, quality, messages_for_user, ... }
    """
    data = result.get("mcp_response") or result or {}

    requirements: List[Dict[str, Any]] = data.get("requirements") or []
    testcases: List[Dict[str, Any]] = (
        data.get("testcases")
        or data.get("manual_testcases")
        or []
    )
    traceability_matrix: List[Dict[str, Any]] = data.get("traceability_matrix") or []
    quality: Dict[str, Any] = data.get("quality") or {}
    messages_for_user: List[str] = data.get("messages_for_user") or []

    # Optional pass-throughs (not used by UI, but kept for completeness)
    coverage: Dict[str, Any] = data.get("coverage") or {}
    charts: Dict[str, Any] = data.get("charts") or {}
    iteration = data.get("iteration")

    return {
        "requirements": requirements,
        "testcases": testcases,
        "traceability_matrix": traceability_matrix,
        "quality": quality,
        "messages_for_user": messages_for_user,
        # extras (safe to ignore in UI)
        "coverage": coverage,
        "charts": charts,
        "iteration": iteration,
    }


def normalize_simple_text_agent(result: Dict[str, Any], code_field_candidates=None) -> str:
    """
    For code-gen agents (Cypress/Playwright) that return a blob of code somewhere in the payload.
    Returns the best-effort code string.

    code_field_candidates: ordered list of keys to look for (defaults below).
    """
    if code_field_candidates is None:
        code_field_candidates = ["cypress_code", "playwright_code", "code", "script", "result"]

    data = result.get("agent_response") or result
    # Try direct candidates
    for key in code_field_candidates:
        val = data.get(key)
        if isinstance(val, str) and val.strip():
            return val

    # Try nested 'data' or 'mcp_response'
    for nest_key in ["data", "mcp_response"]:
        inner = data.get(nest_key)
        if isinstance(inner, dict):
            for key in code_field_candidates:
                val = inner.get(key)
                if isinstance(val, str) and val.strip():
                    return val

    # Fallback: stringify entire payload for debugging
    return str(data)
