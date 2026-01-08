# frontend/services/playwright_agent_client.py
"""
Thin client for testcase2playwright_agent.
Takes agent_url from the caller (tab), does NOT read env vars.
"""

from typing import List, Tuple, Dict, Any
import requests

DEFAULT_TIMEOUT_SECS = 300


def _safe_json(resp: requests.Response) -> Dict[str, Any]:
    """Return parsed JSON or a helpful snippet if not JSON."""
    try:
        return resp.json()
    except Exception:
        return {
            "error": "Agent returned non-JSON response",
            "status": resp.status_code,
            "text": resp.text[:2000],
        }


def call_playwright_agent(
    *,
    agent_url: str,
    query: str,
    files: List[Tuple[str, bytes, str]],
    timeout: int = DEFAULT_TIMEOUT_SECS,
) -> Dict[str, Any]:
    """
    Send manual test cases (Excel/Docx/PDF/etc.) to testcase2playwright_agent.

    Parameters
    ----------
    agent_url : str
        Full endpoint to POST to, e.g. "http://localhost:8003/agent/upload"
    query : str
        Free-text prompt/notes (optional).
    files : list[(filename, bytes, mime)]
        Uploaded manual test-case files.
    timeout : int
        HTTP timeout in seconds.

    Returns
    -------
    dict : parsed JSON from the agent or {"error": "..."}.
    """
    print(f"[playwright_agent_client] → {agent_url}")
    print(f"  files={[f[0] for f in files]}")
    print(f"  query_len={len(query or '')}")

    # Multipart body
    mfiles = [("files", (name, content, mime or "application/octet-stream"))
              for (name, content, mime) in (files or [])]
    form = {
        "query": query or "",
        # intentionally NOT sending base_url/include_parsed_json
    }

    try:
        resp = requests.post(agent_url, data=form, files=mfiles, timeout=timeout)
        resp.raise_for_status()
        result = _safe_json(resp)
        print(f"[playwright_agent_client] ← keys={list(result.keys()) if isinstance(result, dict) else type(result)}")
        return result
    except requests.RequestException as e:
        return {"error": f"HTTP error calling Playwright agent {agent_url}: {e}"}
    except Exception as e:
        return {"error": f"Unexpected error calling Playwright agent {agent_url}: {e}"}
