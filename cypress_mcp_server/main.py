# cypress_mcp_server/main.py
from fastapi import FastAPI, UploadFile, File, Form
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
import pandas as pd, io, json, csv
from typing import List, Dict, Any, Optional
from .cypress_codegen import (generate_project, CYPRESS_PROMPT, 
        _normalize_paths, _ensure_required, _ensure_page_skeletons,
        _ensure_fixtures, _ensure_it_titles_with_keys,
        _finalize_single_package_json)
from mcp_core.llm_client import generate_json  # used by /mcp/cypress.codegen

app = FastAPI(title="cypress-mcp")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

# ---------------------------- Helpers ----------------------------

def _xlsx_to_records(b: bytes, preferred_sheet: str = "Test Cases") -> List[Dict[str, Any]]:
    """Robust sheet selection: exact → trimmed/lower → contains → first sheet."""
    try:
        xf = pd.ExcelFile(io.BytesIO(b))
        sheets = xf.sheet_names or []
        # exact
        if preferred_sheet in sheets:
            df = xf.parse(preferred_sheet)
        else:
            norm = {s.strip().lower(): s for s in sheets}
            key = preferred_sheet.strip().lower()
            if key in norm:
                df = xf.parse(norm[key])
            else:
                cands = [s for s in sheets if key in s.strip().lower()]
                df = xf.parse(cands[0] if cands else (sheets[0] if sheets else None))
        if df is None or df.empty:
            return []
        return df.fillna("").to_dict(orient="records")
    except Exception:
        return []


# ------------------ UI-friendly “agent” routes ------------------

@app.post("/agent/upload")
async def upload(query: str = Form(""), files: List[UploadFile] = File(default_factory=list)):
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

# ------------------ MCP-compat typed-reader shims ------------------

@app.post("/mcp.xlsx.read")
async def mcp_xlsx_read(file: UploadFile = File(...), sheet: str = Form("Test Cases")):
    b = await file.read()
    rows = _xlsx_to_records(b, preferred_sheet=sheet)
    text = json.dumps(rows, ensure_ascii=False)
    try:
        sheets = pd.ExcelFile(io.BytesIO(b)).sheet_names
    except Exception:
        sheets = []
    return {"filename": file.filename, "text": text, "metadata": {"requested_sheet": sheet, "available_sheets": sheets}}

# ------------------ NEW: cypress codegen MCP tool ------------------
@app.post("/mcp/cypress.codegen")
async def mcp_cypress_codegen(payload: Dict[str, Any]):
    """
    Expects: {"manual_testcases_text": "...", "hints": {...}}
    Returns: {"files": [...], "notes": [...], "cypress_code": "<preview>"}
    """
    
    manual_text = (payload or {}).get("manual_testcases_text") or ""
    hints = (payload or {}).get("hints") or {}

    ctx = []
    if hints:
        try:
            ctx.append("Hints:\n" + json.dumps(hints, ensure_ascii=False, indent=2))
        except Exception:
            pass

    prompt = CYPRESS_PROMPT + "\n\n" + "\n".join(ctx + [manual_text])

    # 1) Let the LLM generate everything
    model_out = generate_json(prompt, temperature=0.15, max_output_tokens=40000)
    files = [f for f in (model_out.get("files") or [])
             if isinstance(f, dict) and "path" in f and "content" in f]
    notes = model_out.get("notes", [])

    # -------- Minimal, generic fixups (no brittle heuristics) --------

    # a) Normalize paths
    files = _normalize_paths(files)

    # b) Extract sample_rows (if the model produced e2e/data/testcases.json)
    def _extract_rows_from_files(fs: List[dict]) -> List[dict]:
        for f in fs:
            p = (f["path"] or "").strip().lower()
            if p == "e2e/data/testcases.json" or p.endswith("/e2e/data/testcases.json"):
                try:
                    data = json.loads(f["content"])
                    if isinstance(data, list):
                        return data
                except Exception:
                    pass
        return []
    sample_rows = _extract_rows_from_files(files)

    # c) Ensure required scaffolds (ESM config, support file, README, fixtures stub)
    files = _ensure_required(files)

    # d) Make sure there is a page object for each generated spec
    files = _ensure_page_skeletons(files)

    # e) Ensure fixtures contain ONLY Data per Key/TC#, and cover ALL rows
    #    (even if the model omitted some)
    if sample_rows:
        files = _ensure_fixtures(files, sample_rows)  # builds cypress/fixtures/testData.json
        files = (files)        # remove Title/Steps/etc if the model added them

    # f) Enforce titles in specs: it('<Key|TC#> - <Title>', ...)
    if sample_rows:
        files = _ensure_it_titles_with_keys(files, sample_rows)

    # g) Final hammer: replace any model-written package.json with one canonical, pinned file
    files = _finalize_single_package_json(files)

    # Pick a preview (first spec or README)
    preview = model_out.get("cypress_code") or ""
    if not preview:
        for f in files:
            p = (f["path"] or "").lower()
            if p.endswith(".spec.js") or p.endswith("readme.md"):
                preview = f.get("content", "") or preview
                if preview:
                    break

    return JSONResponse({"files": files, "notes": notes, "cypress_code": preview})
