# utils/files.py
from __future__ import annotations
from typing import Optional
import io
import csv
import pandas as pd

# These imports are optional; we guard them so the app doesn't crash if missing
try:
    import docx  # python-docx
except Exception:
    docx = None

try:
    import pdfminer.high_level as pdfminer_high
except Exception:
    pdfminer_high = None


def _read_bytes(uploaded_file) -> bytes:
    if uploaded_file is None:
        return b""
    # Streamlit's UploadedFile supports getvalue(); fall back to read()
    try:
        return uploaded_file.getvalue()
    except Exception:
        try:
            return uploaded_file.read()
        except Exception:
            return b""


def _safe_decode(b: bytes) -> str:
    if not b:
        return ""
    for enc in ("utf-8", "utf-16", "latin-1"):
        try:
            return b.decode(enc)
        except Exception as e:
            print(f"[frontend] decode failed with {enc}: {e}")
            continue
    return ""


def _docx_to_text(b: bytes) -> str:
    if not docx:
        return ""
    try:
        buf = io.BytesIO(b)
        doc = docx.Document(buf)
        return "\n".join(p.text for p in doc.paragraphs if p.text is not None)
    except Exception:
        return ""


def _pdf_to_text(b: bytes) -> str:
    if not pdfminer_high:
        return ""
    try:
        buf = io.BytesIO(b)
        return pdfminer_high.extract_text(buf) or ""
    except Exception:
        return ""


def _csv_to_text(b: bytes) -> str:
    try:
        txt = _safe_decode(b)
        rows = []
        for row in csv.reader(io.StringIO(txt)):
            rows.append(", ".join(row))
        return "\n".join(rows)
    except Exception:
        return ""


def _xlsx_to_text(b: bytes) -> str:
    try:
        buf = io.BytesIO(b)
        # Read all sheets, join as text
        xls = pd.ExcelFile(buf)
        parts = []
        for sheet in xls.sheet_names:
            df = xls.parse(sheet)
            parts.append(f"# Sheet: {sheet}\n{df.to_csv(index=False)}")
        return "\n\n".join(parts)
    except Exception:
        return ""


def file_to_text(uploaded_file) -> str:
    """
    Convert an uploaded file to plain text for the agents.
    Supports: txt, docx, pdf, csv, xlsx, xml (xml treated as text)
    Returns empty string on failure.
    """
    if uploaded_file is None:
        return ""

    name = (uploaded_file.name or "").lower()
    mime = (uploaded_file.type or "").lower()
    b = _read_bytes(uploaded_file)

    # Simple extension routing (prefer explicit)
    if name.endswith(".txt"):
        return _safe_decode(b)
    if name.endswith(".docx"):
        return _docx_to_text(b) or _safe_decode(b)
    if name.endswith(".pdf"):
        return _pdf_to_text(b) or _safe_decode(b)
    if name.endswith(".csv"):
        return _csv_to_text(b) or _safe_decode(b)
    if name.endswith(".xlsx") or name.endswith(".xlsm") or name.endswith(".xls"):
        return _xlsx_to_text(b) or _safe_decode(b)
    if name.endswith(".xml") or "xml" in mime:
        return _safe_decode(b)

    # Fallback based on mime
    if "text" in mime:
        return _safe_decode(b)
    if "pdf" in mime:
        return _pdf_to_text(b) or _safe_decode(b)
    if "word" in mime or "officedocument.wordprocessingml" in mime:
        return _docx_to_text(b) or _safe_decode(b)
    if "excel" in mime or "spreadsheet" in mime:
        return _xlsx_to_text(b) or _safe_decode(b)
    if "csv" in mime:
        return _csv_to_text(b) or _safe_decode(b)

    # Last resort
    return _safe_decode(b)
