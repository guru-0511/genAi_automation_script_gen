from __future__ import annotations
import os
import requests
from typing import List, Tuple, Dict, Any, Optional

DEFAULT_TIMEOUT_SECS = 300  # generous for file flows; tune as needed


def call_agent(url: str, text: str, timeout: int = DEFAULT_TIMEOUT_SECS) -> Dict[str, Any]:
    """
    POST JSON to an agent endpoint that expects free-form text.
    Returns parsed JSON (or {"error": "..."} on failure).
    """
    try:
        resp = requests.post(url, json={"text": text}, timeout=timeout)
        resp.raise_for_status()
        return _safe_json(resp)
    except requests.RequestException as e:
        return {"error": f"HTTP error calling agent {url}: {e}"}
    except Exception as e:
        return {"error": f"Unexpected error calling agent {url}: {e}"}


def call_agent_multipart(
    url: str,
    query: str,
    files: List[Tuple[str, bytes, str]],
    extra_form: Optional[Dict[str, Any]] = None,
    timeout: int = DEFAULT_TIMEOUT_SECS,
) -> Dict[str, Any]:
    """
    POST multipart/form-data to an agent endpoint that accepts files and a query string.
    - files: list of tuples (filename, content_bytes, mime_type)
    - query: additional text prompt / context for the agent
    - extra_form: optional additional fields to include in the form (dict)

    Returns parsed JSON (or {"error": "..."} on failure).
    """
    try:
        # Prepare files payload for requests
        mfiles = [("files", (name, content, mime or "application/octet-stream"))
                  for (name, content, mime) in (files or [])]
        form = {"query": query or ""}
        if extra_form:
            for k, v in extra_form.items():
                form[k] = v

        resp = requests.post(url, data=form, files=mfiles, timeout=timeout)
        resp.raise_for_status()
        return _safe_json(resp)
    except requests.RequestException as e:
        return {"error": f"HTTP error calling agent {url}: {e}"}
    except Exception as e:
        return {"error": f"Unexpected error calling agent {url}: {e}"}


def _safe_json(resp: requests.Response) -> Dict[str, Any]:
    try:
        return resp.json()
    except Exception:
        # Fallback: return text to aid debugging
        return {
            "error": "Agent returned non-JSON response", 
            "status": resp.status_code, 
            "text": resp.text[:2000]
        }