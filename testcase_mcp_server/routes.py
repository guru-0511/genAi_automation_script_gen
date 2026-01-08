# testcase_mcp_server/routes.py
import io
import base64
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, UploadFile, File, Body, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from mcp_core import models
from mcp_core.config import settings
from mcp_core.extraction import (
    _read_txt, _read_docx, _read_pdf, _read_csv, _read_xlsx, _read_xml
)
from .services.req2testcase_service import reqs_to_manual
from .services.export_service import (
    build_df_for_testcases,
    dataframe_to_csv_bytes,
    dataframe_to_xlsx_bytes,
)

router = APIRouter()

# ---------------------- Health ---------------------- #
@router.get("/health")
def health():
    return {
        "mode": "llm" if (settings.OPENAI_API_KEY and not settings.FORCE_FALLBACK) else "fallback",
        "model": settings.OPENAI_MODEL,
        "refinement_enabled": settings.REFINEMENT_ENABLED,
        "max_refines": settings.MAX_LLM_REFINES,
        "per_req_cap": settings.MAX_LLM_REFINES_PER_REQ,
    }

# ---------------------- Extraction ---------------------- #
@router.post("/mcp.file.read", response_model=models.FileReadResponse)
async def mcp_file_read(file: UploadFile = File(...)):
    content = await file.read()
    return models.FileReadResponse(
        filename=file.filename,
        bytes=base64.b64encode(content).decode("utf-8"),
        size=len(content),
        mime=file.content_type or "application/octet-stream",
    )

@router.post("/mcp.txt.read", response_model=models.TextExtractionResponse)
async def mcp_txt_read(file: UploadFile = File(...)):
    content = await file.read()
    print(f"[MCP] pdf.read called with {file.filename}, size={len(content)} bytes")
    return _read_txt(file.filename, content)    

@router.post("/mcp.docx.read", response_model=models.TextExtractionResponse)
async def mcp_docx_read(file: UploadFile = File(...)):
    content = await file.read()
    return _read_docx(file.filename, content)

@router.post("/mcp.pdf.read", response_model=models.TextExtractionResponse)
async def mcp_pdf_read(ocr: bool = Query(False), file: UploadFile = File(...)):
    content = await file.read()
    return _read_pdf(file.filename, content, ocr=ocr)

@router.post("/mcp.csv.read", response_model=models.TextExtractionResponse)
async def mcp_csv_read(file: UploadFile = File(...)):
    content = await file.read()
    return _read_csv(file.filename, content)

@router.post("/mcp.xlsx.read", response_model=models.TextExtractionResponse)
async def mcp_xlsx_read(file: UploadFile = File(...)):
    content = await file.read()
    return _read_xlsx(file.filename, content)

@router.post("/mcp.xml.read", response_model=models.TextExtractionResponse)
async def mcp_xml_read(file: UploadFile = File(...)):
    content = await file.read()
    return _read_xml(file.filename, content)

# ---------------------- Req → Manual ---------------------- #
@router.post("/mcp/req2/manual", response_model=models.Req2ManualResponse)
async def mcp_req2_manual(payload: models.Req2ManualRequest):
    txt = (payload.requirements_text or "")

    print(f"[MCP] req2/manual: len={len(txt)} preview={txt[:160].replace(chr(10),' ')}")
    print(f"[MCP] req2/manual: source_hint={payload.source_hint!r}")
    print(f"[MCP] req2/manual: strict_table_only={bool(payload.strict_table_only)}")
    if payload.figma_link:
        print(f"[MCP] req2/manual: figma_link={payload.figma_link}")

    return reqs_to_manual(
        requirements_text=payload.requirements_text,
        additional_requirements=payload.additional_requirements or [],
        source_hint=payload.source_hint,
        # tests_per_requirement=payload.tests_per_requirement,
        tests_per_requirement=payload.tests_per_requirement,
        strict_table_only=bool(payload.strict_table_only),
        figma_link=payload.figma_link,
    )

# ---------------------- Export (CSV/XLSX) ---------------------- #
class ExportReq(BaseModel):
    testcases: List[Dict[str, Any]]
    defaults: Optional[Dict[str, Any]] = None  # e.g. {"type":"Functional","priority":"High","status":"P"}
    filename: Optional[str] = None             # base name without extension
    format: str = "csv"                        # "csv" | "xlsx"

@router.post("/mcp/req2/manual.export")
def export_testcases(payload: ExportReq = Body(...)):
    df = build_df_for_testcases(payload.testcases, payload.defaults or {})
    fmt = (payload.format or "csv").lower()
    base = payload.filename or "testcases"

    if fmt == "xlsx":
        data = dataframe_to_xlsx_bytes(df)
        media = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        fn = f"{base}.xlsx"
    else:
        data = dataframe_to_csv_bytes(df)
        media = "text/csv"
        fn = f"{base}.csv"

    return StreamingResponse(
        io.BytesIO(data),
        media_type=media,
        headers={"Content-Disposition": f'attachment; filename="{fn}"'}
    )
