import os, aiohttp, mimetypes
from typing import List, Tuple, Optional, Dict, Any

# Point this to your MCP server that exposes typed readers + cypress.codegen
# Example: http://localhost:8006/mcp
CYPRESS_MCP_URL = os.getenv("CYPRESS_MCP_URL", "http://localhost:8005/mcp")

# ------------- HTTP helper (same as your Playwright agent) -------------
async def call_api(method: str, url: str, json_body=None, params=None, data=None, files=None) -> dict:
    print(f"[Service → MCP] {method.upper()} {url}")
    timeout = aiohttp.ClientTimeout(total=300)
    async with aiohttp.ClientSession(timeout=timeout) as session:
        try:
            if method.lower() == "post":
                if files:
                    form = aiohttp.FormData()
                    if data:
                        for k, v in (data or {}).items():
                            form.add_field(k, str(v))
                    for (field, (fname, raw, mime)) in files or []:
                        form.add_field(field, raw, filename=fname, content_type=mime or "application/octet-stream")
                    async with session.post(url, data=form, params=params) as resp:
                        resp.raise_for_status()
                        return await resp.json()
                else:
                    async with session.post(url, json=json_body, params=params) as resp:
                        resp.raise_for_status()
                        return await resp.json()
            else:
                async with session.get(url, params=params) as resp:
                    resp.raise_for_status()
                    return await resp.json()
        except Exception as e:
            return {"error": f"API call failed: {e}", "url": url}

def _mcp_reader(ext: str) -> str:
    """
    Map extension → typed reader endpoints:
    .../mcp.xlsx.read, .docx.read, .pdf.read, .txt.read, .csv.read, .xml.read
    """
    ext = (ext or "").lower()
    if ext == "txt":  return f"{CYPRESS_MCP_URL}.txt.read"
    if ext == "docx": return f"{CYPRESS_MCP_URL}.docx.read"
    if ext == "pdf":  return f"{CYPRESS_MCP_URL}.pdf.read"
    if ext == "csv":  return f"{CYPRESS_MCP_URL}.csv.read"
    if ext == "xlsx": return f"{CYPRESS_MCP_URL}.xlsx.read"
    if ext == "xml":  return f"{CYPRESS_MCP_URL}.xml.read"
    return f"{CYPRESS_MCP_URL}.file.read"

async def typed_read(fname: str, raw: bytes) -> str:
    ext = (fname.rsplit(".", 1)[-1] if "." in fname else "").lower()
    mime = mimetypes.guess_type(fname)[0] or "application/octet-stream"
    endpoint = _mcp_reader(ext)
    data = await call_api("post", endpoint, files=[("file", (fname, raw, mime))])
    if isinstance(data, dict) and "text" in data and isinstance(data["text"], str):
        return data["text"].strip()
    return ""

# ------------- Cypress codegen calls -------------

async def call_cypress_codegen_agent(
    manual_text: str,
    hints: Optional[Dict[str, Any]] = None,
) -> dict:
    """
    Call your Cypress codegen MCP endpoint.
    Endpoint example: {CYPRESS_MCP_URL}/cypress.codegen
    Body should return {files:[{path,content}], notes:[], cypress_code:"..."}.
    """
    url = f"{CYPRESS_MCP_URL}/cypress.codegen"
    body = {
        "manual_testcases_text": manual_text or "",
        "hints": hints or {},
        "response_shape": {"include_files": True, "include_notes": True, "include_cypress_code": True},
        "target_language": "javascript",
        "pattern": "pom",  # keep parity with Playwright POM pattern
    }
    print(f"[t2c→MCP] POST {url} (len={len(manual_text or '')})")
    return await call_api("post", url, json_body=body)

def _extract_code(payload: Dict[str, Any]) -> str:
    """
    Normalize various shapes the MCP may return into a single code string for the UI.
    """
    if not isinstance(payload, dict):
        return ""
    code = payload.get("cypress_code")
    if isinstance(code, str) and code.strip():
        return code

    files = payload.get("files") or []
    if isinstance(files, list) and files:
        candidates = []
        for f in files:
            p = (f.get("path") or "").lower()
            if p.endswith(".spec.js") or p.endswith("readme.md"):
                candidates.append(f.get("content") or "")
        joined = "\n\n".join(candidates).strip()
        if joined:
            return joined

    raw = payload.get("raw") or ""
    if isinstance(raw, str) and raw.strip():
        return raw
    return ""

async def route_text_to_cypress_codegen(text: str) -> dict:
    payload = await call_cypress_codegen_agent(text or "", hints=None)
    code = _extract_code(payload)
    return {
        "cypress_code": code,
        "files": payload.get("files", []),
        "notes": payload.get("notes", []),
    }

async def route_files_to_cypress_codegen(query: str, files: List[Tuple[str, bytes, str]]) -> dict:
    # 1) Convert uploaded files to text (typed readers)
    parts: List[str] = []
    for (name, raw, mime) in (files or []):
        txt = await typed_read(name, raw)
        if txt:
            parts.append(txt)
    aggregated = "\n\n".join(p for p in parts if p)

    # 2) Combine with free-text query (if any)
    manual_text = (aggregated + ("\n\n" + query if query else "")).strip()

    # 3) Call Cypress codegen MCP
    payload = await call_cypress_codegen_agent(manual_text, hints=None)
    code = _extract_code(payload)
    return {
        "cypress_code": code,
        "files": payload.get("files", []),
        "notes": payload.get("notes", []),
    }
