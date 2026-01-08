from fastapi import FastAPI, UploadFile, File, Form
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
import pandas as pd, io, json
from typing import List, Dict, Any, Optional
from .playwright_codegen import (generate_project, PLAYWRIGHT_PROMPT, 
        _normalize_paths, _ensure_required, _ensure_page_skeletons,
        _ensure_fixtures, _ensure_it_titles_with_keys, 
        _finalize_single_package_json_pw)
from mcp_core.llm_client import generate_json  # used by /mcp/playwright.codegen

app = FastAPI(title="playwright-mcp")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

def _xlsx_to_records(b: bytes, preferred_sheet: str = "Test Cases") -> List[Dict[str, Any]]:
    """Robust sheet selection: exact → trimmed/lower → contains → first sheet."""
    try:
        xf = pd.ExcelFile(io.BytesIO(b))
        sheets = xf.sheet_names or []
        # exact
        if preferred_sheet in sheets:
            df = xf.parse(preferred_sheet)
        else:
            # trimmed/lower
            norm = {s.strip().lower(): s for s in sheets}
            key = preferred_sheet.strip().lower()
            if key in norm:
                df = xf.parse(norm[key])
            else:
                # contains or fallback first
                cands = [s for s in sheets if key in s.strip().lower()]
                df = xf.parse(cands[0] if cands else (sheets[0] if sheets else None))
        if df is None or df.empty:
            return []
        return df.fillna("").to_dict(orient="records")
    except Exception:
        return []

# ------------------ Your existing “agent” routes (UI-friendly) ------------------

@app.post("/agent/upload")
async def upload(query: str = Form(""), files: list[UploadFile] = File(default_factory=list)):
    xlsx = None
    for f in files or []:
        if f.filename.lower().endswith(".xlsx"):
            xlsx = await f.read()
            break
    rows = _xlsx_to_records(xlsx) if xlsx else []
    out = generate_project(rows, query or "")
    return JSONResponse(out)

@app.post("/agent")
async def text_only(text: str = Form("")):
    out = generate_project([], text or "")
    return JSONResponse(out)

# ------------------ NEW: MCP-compat shims your agent is calling ------------------

@app.post("/mcp.xlsx.read")
async def mcp_xlsx_read(file: UploadFile = File(...), sheet: str = Form("Test Cases")):
    """Typed-reader shim to match t2p’s expectations."""
    b = await file.read()
    rows = _xlsx_to_records(b, preferred_sheet=sheet)
    text = json.dumps(rows, ensure_ascii=False)
    # useful debug: which sheets did we see?
    try:
        sheets = pd.ExcelFile(io.BytesIO(b)).sheet_names
    except Exception:
        sheets = []
    return {"filename": file.filename, "text": text, "metadata": {"requested_sheet": sheet, "available_sheets": sheets}}


@app.post("/mcp/playwright.codegen")
async def mcp_playwright_codegen(payload: Dict[str, Any]):
    manual_text = (payload or {}).get("manual_testcases_text") or ""
    hints = (payload or {}).get("hints") or {}

    ctx = []
    if hints:
        try:
            ctx.append("Hints:\n" + json.dumps(hints, ensure_ascii=False, indent=2))
        except Exception:
            pass

    prompt = PLAYWRIGHT_PROMPT + "\n\n" + "\n".join(ctx + [manual_text])

    # 1) Ask model for full project
    model_out = generate_json(prompt, temperature=0.15, max_output_tokens=40000)
    files = [f for f in (model_out.get("files") or [])
             if isinstance(f, dict) and "path" in f and "content" in f]
    notes = model_out.get("notes", [])

    # 2) normalize
    files = _normalize_paths(files)

    # 3) try to read rows (if model produced e2e/data/testcases.json)
    sample_rows = []
    for f in files:
        p = (f.get("path") or "").strip().lower()
        if p.endswith("e2e/data/testcases.json"):
            try:
                data = json.loads(f.get("content") or "[]")
                if isinstance(data, list):
                    sample_rows = data
            except Exception:
                pass
            break

    # 4) ensure_required
    files = _ensure_required(files)

    # 5) ensure_page_skeletons
    files = _ensure_page_skeletons(files)

    # 6) fixtures + titles (only if we have rows)
    if sample_rows:
        files = _ensure_fixtures(files, sample_rows)
        files = _ensure_it_titles_with_keys(files, sample_rows)

    # 7) finalize package.json
    files = _finalize_single_package_json_pw(files)

    # 8) preview
    preview = model_out.get("playwright_code") or ""
    if not preview:
        for f in files:
            lp = (f["path"] or "").lower()
            if lp.endswith(".spec.js") or lp.endswith("readme.md"):
                preview = f.get("content") or ""
                if preview:
                    break

    return JSONResponse({"files": files, "notes": notes, "playwright_code": preview})