import os, aiohttp, mimetypes
from typing import List, Tuple, Optional, Dict, Any
import sys
sys.path.append(os.path.dirname(os.path.dirname(os.path.dirname(__file__))))
from mcp_core.figma_client import FigmaClient

# 🔧 MCP base URL – keep as .../mcp so we can append tool paths directly
REQ2TEST_MCP_URL = os.getenv("REQ2TEST_MCP_URL", "http://localhost:8004/mcp")

# ------------- low-level HTTP -------------
async def call_api(method: str, url: str, json_body=None, params=None, data=None, files=None) -> dict:
    print(f"[Service → MCP] {method.upper()} {url} | json_keys={list(json_body.keys()) if isinstance(json_body, dict) else None} | files={[f[1][0] for f in files] if files else None}")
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
                        result = await resp.json()
                        print(f"[MCP → Service] HTTP {resp.status} | keys={list(result.keys()) if isinstance(result, dict) else type(result)}")
                        return result
                else:
                    async with session.post(url, json=json_body, params=params) as resp:
                        resp.raise_for_status()
                        result = await resp.json()
                        print(f"[MCP → Service] HTTP {resp.status} | keys={list(result.keys()) if isinstance(result, dict) else type(result)}")
                        return result
            else:
                async with session.get(url, params=params) as resp:
                    resp.raise_for_status()
                    result = await resp.json()
                    print(f"[MCP → Service] HTTP {resp.status} | keys={list(result.keys()) if isinstance(result, dict) else type(result)}")
                    return result
        except Exception as e:
            return {"error": f"API call failed: {e}", "url": url}

def _mcp(url_path: str) -> str:
    # helper to join base + absolute MCP path (which starts with /mcp/...)
    return f"{REQ2TEST_MCP_URL}{url_path}"

async def post_file_to_mcp(path: str, fname: str, raw: bytes, mime: str) -> dict:
    # url = f"{REQ2TEST_MCP_URL}{path}"
    return await call_api("post", path, files=[("file", (fname, raw, mime))])

async def post_json_to_mcp(path: str, body: dict) -> dict:
    # url = f"{REQ2TEST_MCP_URL}{path}"
    # print('mcp url:', url)
    return await call_api("post", path, json_body=body)

# ------------- typed readers -------------
async def mcp_read_file_for_text(fname: str, raw: bytes) -> str:
    ext = (fname.rsplit(".", 1)[-1] if "." in fname else "").lower()
    mime = mimetypes.guess_type(fname)[0] or "application/octet-stream"

    endpoint = None
    if ext == "txt":
        endpoint = f"{REQ2TEST_MCP_URL}.txt.read"
    elif ext == "docx":
        endpoint = f"{REQ2TEST_MCP_URL}.docx.read"
    elif ext == "pdf":
        endpoint = f"{REQ2TEST_MCP_URL}.pdf.read"
    elif ext == "csv":
        endpoint = f"{REQ2TEST_MCP_URL}.csv.read"
    elif ext == "xlsx":
        endpoint = f"{REQ2TEST_MCP_URL}.xlsx.read"
    elif ext == "xml":
        endpoint = f"{REQ2TEST_MCP_URL}.xml.read"
    else:
        # Fallback: just read raw; UI still can show bytes but no text
        endpoint = f"{REQ2TEST_MCP_URL}.file.read"

    if endpoint.endswith(".file.read"):
        data = await call_api("post", endpoint, files=[("file", (fname, raw, mime))])
        if "bytes" in data:
            return ""  # no text from generic
        return ""
    
    # data = await post_file_to_mcp(endpoint, fname, raw, mime)

    data = await call_api("post", endpoint, files=[("file", (fname, raw, mime))])

    # Typed readers return {filename, text, metadata}
    if "text" in data and isinstance(data["text"], str):
        return data["text"].strip()


    return ""

# ------------- business calls -------------
async def call_req_to_manual_mcp_agent(
    requirements_text: str,
    extra_requirements: Optional[list] = None,
    source_hint: Optional[str] = None,
    tests_per_requirement: Optional[int] = None,
    figma_link: Optional[str] = None,
) -> dict:
    url = f"{REQ2TEST_MCP_URL}/req2/manual"
    body = {
        "requirements_text": requirements_text or "",
        "additional_requirements": extra_requirements or [],
    }
    if source_hint:
        body["source_hint"] = source_hint
    if tests_per_requirement is not None:
        body["tests_per_requirement"] = int(tests_per_requirement)
    if figma_link:
        body["figma_link"] = figma_link
        print(f"[Agent→MCP] Including Figma link: {figma_link}")

     # 3) Correct path (single /mcp prefix now that base has no /mcp)
    # return await post_json_to_mcp(url, body)
    print(f"[Agent→MCP] Calling {url} ...")
    return await call_api("post", url, json_body=body)

# ------------- dispatchers -------------
async def route_req2testcase_query(
    query: str,
    files: List[Tuple[str, bytes, str]],
    tests_per_requirement: int = 2,
) -> dict:
    """
    Back-compat wrapper: aggregate the uploaded files -> text,
    derive source_hint, collect additional lines from `query`,
    and call the unified MCP endpoint.
    """
    # 1) Extract text from each file (typed readers for pdf/docx/csv/xlsx/xml; local decode for txt)
    texts = []
    kinds = []
    for (name, raw, mime) in (files or []):
        ext = (name.rsplit(".", 1)[-1].lower() if "." in name else "")
        kinds.append(ext)
        txt = await mcp_read_file_for_text(name, raw)
        if txt:
            texts.append(txt)

    aggregated = "\n\n".join(t.strip() for t in texts if t and t.strip())

    # 2) Decide a source_hint (single kind => that ext, else "mixed")
    source_hint: Optional[str] = "mixed"
    if kinds and len(set(kinds)) == 1:
        source_hint = (kinds[0] or "txt")

    # 3) Lines from the free-text query become “additional_requirements”
    additional = [ln.strip() for ln in (query or "").splitlines() if ln.strip()]

    # 4) Call the actual generator
    return await call_req_to_manual_mcp_agent(
        requirements_text=aggregated,
        extra_requirements=additional,
        source_hint=source_hint,
        tests_per_requirement=tests_per_requirement,
    )

async def route_req2testcase_with_files(
    query: str,
    files: List[Tuple[str, bytes, str]],
    tests_per_requirement: int = 2,
    figma_link: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Legacy entrypoint expected by router_agent.py.
    - Aggregates text from uploaded files
    - Derives a source_hint
    - Splits 'query' into additional requirement lines
    - If no files/text but Figma link provided, extracts requirements from Figma
    - Calls the unified MCP '/mcp/req2/manual' endpoint via our new helper.
    """
    """
    Keyword-only parameter for tests_per_requirement prevents duplicate passing.
    """
    print(f"[RouterSvc] route_req2testcase_with_files: qlen={len(query or '')}, "
          f"files={len(files)}, tpr={tests_per_requirement}")
    if figma_link:
        print(f"[RouterSvc] Figma link: {figma_link}")

    # Each tuple is (filename, raw_bytes, mime)
    texts: List[str] = []
    kinds: List[str] = []

    for (name, raw, mime) in (files or []):
        ext = (name.rsplit(".", 1)[-1].lower() if "." in name else "")
        kinds.append(ext)
        # Uses your existing typed-reader wrapper. For .txt we decode locally,
        # otherwise we POST to the correct /mcp.<type>.read endpoint.
        txt = await mcp_read_file_for_text(name, raw)
        if txt:
            texts.append(txt)

    aggregated = "\n\n".join(t.strip() for t in texts if t and t.strip())

    # If all files are same type -> that type; else "mixed".
    source_hint: Optional[str] = "mixed"
    if kinds and len(set(kinds)) == 1:
        source_hint = (kinds[0] or "txt")

    # Free-text query -> additional requirement lines
    additional = [ln.strip() for ln in (query or "").splitlines() if ln.strip()]

    # 🆕 FIGMA-ONLY MODE: If no requirements provided but Figma link exists, extract from Figma
    if not aggregated and not additional and figma_link:
        print(f"[RouterSvc] No requirements provided. Extracting from Figma: {figma_link}")
        try:
            figma_client = FigmaClient()
            figma_requirements = figma_client.extract_requirements_from_file(figma_link)
            if figma_requirements:
                aggregated = "\n\n".join(figma_requirements)
                source_hint = "figma"
                print(f"[RouterSvc] Extracted {len(figma_requirements)} requirements from Figma")
            else:
                print(f"[RouterSvc] Warning: No requirements extracted from Figma")
        except Exception as e:
            print(f"[RouterSvc] Error extracting from Figma: {e}")
            # Continue with empty requirements - will use fallback mode

    print(f"[Agent] Aggregated length={len(aggregated)} | "
      f"source_hint={source_hint} | "
      f"additional={len(additional)} | "
      f"tests_per_requirement={tests_per_requirement}")

    # Delegate to your new unified call
    return await call_req_to_manual_mcp_agent(
        requirements_text=aggregated,
        extra_requirements=additional,
        source_hint=source_hint,
        tests_per_requirement=int(tests_per_requirement),
        figma_link=figma_link,
    )

