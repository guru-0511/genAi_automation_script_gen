# frontend/services/cypress_agent.py
from typing import List, Tuple, Dict, Any
import requests

DEFAULT_TIMEOUT_SECS = 300

def _safe_json(resp: requests.Response) -> Dict[str, Any]:
    try:
        return resp.json()
    except Exception:
        return {
            "error": "Agent returned non-JSON response",
            "status": resp.status_code,
            "text": resp.text[:2000],
        }

def call_cypress_agent(
    *,
    agent_url: str,
    query: str,
    files: List[Tuple[str, bytes, str]],
    timeout: int = DEFAULT_TIMEOUT_SECS,
) -> Dict[str, Any]:
    """
    Send manual test cases (Excel/Docx/PDF/etc.) to testcase2cypress_agent.
    agent_url example: "http://localhost:8002/agent/upload"
    """
    print(f"[cypress_agent_client] → {agent_url}")
    print(f"  files={[f[0] for f in files]}")
    print(f"  query_len={len(query or '')}")

    mfiles = [("files", (name, content, mime or "application/octet-stream"))
              for (name, content, mime) in (files or [])]
    form = {"query": query or ""}

    try:
        resp = requests.post(agent_url, data=form, files=mfiles, timeout=timeout)
        resp.raise_for_status()
        result = _safe_json(resp)
        print(f"[cypress_agent_client] ← keys={list(result.keys()) if isinstance(result, dict) else type(result)}")
        return result
    except requests.RequestException as e:
        return {"error": f"HTTP error calling Cypress agent {agent_url}: {e}"}
    except Exception as e:
        return {"error": f"Unexpected error calling Cypress agent {agent_url}: {e}"}
