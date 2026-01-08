import io, pandas as pd
from typing import Any, Dict
from docx import Document
from pypdf import PdfReader
from lxml import etree
from mcp_core import models
import re
import io, re, csv, tempfile, subprocess, os
from typing import Optional, List

try:
    import camelot  # type: ignore
except Exception:
    camelot = None
try:
  import pdfplumber  # optional, improves PDF table capture
except Exception:
   pdfplumber = None
import csv

def _read_txt(filename: str, content: bytes, encoding: str = "utf-8") -> models.TextExtractionResponse:
    """
    Extract plain text from .txt uploads. Be forgiving on encoding.
    """
    try:
        text = content.decode(encoding, errors="replace")
    except Exception:
        # last resort
        text = content.decode("utf-8", errors="replace")
    meta: Dict[str, Any] = {"type": "txt", "encoding": encoding, "bytes": len(content)}
    return models.TextExtractionResponse(filename=filename, text=text, metadata=meta)


def _read_csv(filename: str, content: bytes) -> models.TextExtractionResponse:
    buf = io.BytesIO(content)
    df = pd.read_csv(buf)
    text = df.to_csv(index=False)
    meta = {"rows": int(df.shape[0]), "cols": int(df.shape[1]), "type": "csv", "columns": list(map(str, df.columns))}
    return models.TextExtractionResponse(filename=filename, text=text, metadata=meta)


def _read_xlsx(filename: str, content: bytes) -> models.TextExtractionResponse:
    buf = io.BytesIO(content)
    xls = pd.ExcelFile(buf)
    parts, sheets_meta = [], {}
    for name in xls.sheet_names:
        df = xls.parse(name)
        parts.append(f"# Sheet: {name}\n{df.to_csv(index=False)}")
        sheets_meta[name] = {"rows": int(df.shape[0]), "cols": int(df.shape[1]), "columns": list(map(str, df.columns))}
    return models.TextExtractionResponse(filename=filename, text="\n".join(parts), metadata={"type": "xlsx", "sheets": xls.sheet_names, "details": sheets_meta})

def _read_docx(filename: str, content: bytes) -> models.TextExtractionResponse:
    d = Document(io.BytesIO(content))
    parts = []
    # Prefer the first table, if present
    if d.tables:
        rows = []
        for r in d.tables[0].rows:
            rows.append([c.text.strip() for c in r.cells])
        if rows:
            buf = io.StringIO()
            w = csv.writer(buf)
            for r in rows:
                w.writerow(r)
            parts.append(buf.getvalue().strip())
    # Also include paragraphs (only as a secondary source)
    para_txt = "\n".join(p.text for p in d.paragraphs if p.text and p.text.strip())
    if para_txt:
        parts.append(para_txt)
    text_out = "\n\n".join(parts).strip()
    return models.TextExtractionResponse(filename=filename, text=text_out, metadata={"type":"docx","tables":len(d.tables)})


def _read_xml(filename: str, content: bytes) -> models.TextExtractionResponse:
    parser = etree.XMLParser(recover=True, remove_blank_text=False)
    root = etree.fromstring(content, parser=parser)  # validates structure

    # IMPORTANT: return ORIGINAL XML string, not joined text nodes
    xml_text = content.decode("utf-8", errors="replace")

    return models.TextExtractionResponse(
        filename=filename,
        text=xml_text,                    # <— raw XML
        metadata={"type": "xml", "root": root.tag}
    )

def _synthesize_csv_from_text(txt: str) -> Optional[str]:
    """
    Try to detect header line with multi-space separated columns and
    build a CSV block (header + contiguous rows).
    """
    if not txt:
        return None

    header_rx = re.compile(
        r"requirement\s*id\s{2,}requirement\s*title\s{2,}requirement\s*description",
        flags=re.IGNORECASE
    )
    lines = txt.splitlines()
    hdr = next((i for i, ln in enumerate(lines) if header_rx.search(ln)), None)
    if hdr is None:
        return None

    block = [lines[hdr].strip()]
    j = hdr + 1
    # collect until a blank line or EOF
    while j < len(lines) and lines[j].strip():
        block.append(lines[j].strip())
        j += 1

    def to_csv_row(s: str) -> str:
        cols = re.split(r"\s{2,}", s.strip())
        return ",".join(c.strip() for c in cols if c is not None)

    csv_text = "\n".join(to_csv_row(b) for b in block if b)
    return csv_text.strip() or None


def _camelot_first_table_to_csv(tmp_pdf_path: str) -> Optional[str]:
    """
    Try Camelot (stream) then (lattice) and return the first reasonable table as CSV text.
    """
    if camelot is None:
        return None

    def _tables_to_csv(tb) -> Optional[str]:
        if not tb or len(tb) == 0:
            return None
        # Pick the largest table by cell count
        t = max(tb, key=lambda x: x.shape[0] * x.shape[1])
        if t.shape[0] < 2 or t.shape[1] < 2:
            return None
        return t.df.to_csv(index=False)

    # Pass 1: stream (good for whitespace tables)
    try:
        tb = camelot.read_pdf(
            tmp_pdf_path,
            pages="all",
            flavor="stream",
            strip_text="\n",
            edge_tol=500
        )
        csv_text = _tables_to_csv(tb)
        if csv_text:
            return csv_text
    except Exception:
        pass

    # Pass 2: stream with a smaller edge_tol (sometimes helps)
    try:
        tb = camelot.read_pdf(
            tmp_pdf_path,
            pages="all",
            flavor="stream",
            strip_text="\n",
            edge_tol=50
        )
        csv_text = _tables_to_csv(tb)
        if csv_text:
            return csv_text
    except Exception:
        pass

    # Pass 3: lattice (if lines exist at all)
    try:
        tb = camelot.read_pdf(
            tmp_pdf_path,
            pages="all",
            flavor="lattice"
        )
        csv_text = _tables_to_csv(tb)
        if csv_text:
            return csv_text
    except Exception:
        pass

    return None


def _pdfplumber_first_table_to_csv(content_bytes: bytes) -> Optional[str]:
    """
    Try pdfplumber page.extract_table() and return the first good table as CSV text.
    """
    if pdfplumber is None:
        return None
    try:
        with pdfplumber.open(io.BytesIO(content_bytes)) as pdf:
            for page in pdf.pages:
                table = page.extract_table()
                if table and len(table) >= 2 and any(len(r) > 1 for r in table):
                    buf_csv = io.StringIO()
                    w = csv.writer(buf_csv)
                    for r in table:
                        w.writerow([(c or "").strip() for c in r])
                    out = buf_csv.getvalue().strip()
                    if out:
                        return out
    except Exception:
        pass
    return None


def _maybe_ocr_bytes_to_searchable_pdf(content_bytes: bytes) -> Optional[bytes]:
    """
    If 'ocrmypdf' is installed, run it to add a text layer.
    Returns new PDF bytes or None on failure/unavailable.
    """
    try:
        # Quick availability check
        _ = subprocess.run(["ocrmypdf", "--version"], capture_output=True)
    except Exception:
        return None

    in_fd, in_path = tempfile.mkstemp(suffix=".pdf")
    out_fd, out_path = tempfile.mkstemp(suffix=".pdf")
    os.close(in_fd); os.close(out_fd)
    try:
        with open(in_path, "wb") as f:
            f.write(content_bytes)
        cmd = [
            "ocrmypdf",
            "--deskew",
            "--rotate-pages",
            "--optimize", "3",
            in_path, out_path
        ]
        res = subprocess.run(cmd, capture_output=True)
        if res.returncode == 0 and os.path.exists(out_path):
            with open(out_path, "rb") as f:
                return f.read()
    except Exception:
        pass
    finally:
        for p in (in_path, out_path):
            try:
                os.remove(p)
            except Exception:
                pass
    return None


def _read_pdf(filename: str, content: bytes, ocr: bool=False) -> models.TextExtractionResponse:
    """
    Prefer a CSV-like block the normalizer can read.
    If a table is found/synthesized -> return ONLY that CSV (no raw page text appended).
    Else -> return extracted page text.
    """
    # 0) Optionally OCR to add a text layer for scanned PDFs
    content_eff = content
    if ocr:
        ocred = _maybe_ocr_bytes_to_searchable_pdf(content)
        if ocred:
            content_eff = ocred

    # 1) Basic page text (for synth fallback / no-table case)
    reader = PdfReader(io.BytesIO(content_eff))
    pages: List[str] = []
    for p in reader.pages:
        try:
            pages.append(p.extract_text() or "")
        except Exception:
            pages.append("")
    txt = "\n".join(pages).strip()

    # 2) Try Camelot first (stream → lattice), using a temp file path
    csv_blocks: List[str] = []
    tmp_path = None
    try:
        with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp:
            tmp.write(content_eff)
            tmp_path = tmp.name
        csv_text = _camelot_first_table_to_csv(tmp_path)
        if csv_text:
            csv_blocks.append(csv_text.strip())
    finally:
        if tmp_path and os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except Exception:
                pass

    # 3) If Camelot fails, try pdfplumber single-table extraction
    if not csv_blocks:
        csv_text = _pdfplumber_first_table_to_csv(content_eff)
        if csv_text:
            csv_blocks.append(csv_text.strip())

    # 4) If still no table, synthesize CSV from multi-space columns in raw text
    if not csv_blocks and txt:
        csv_text = _synthesize_csv_from_text(txt)
        if csv_text:
            csv_blocks.append(csv_text.strip())

    # 5) IMPORTANT: If we have a CSV table, return ONLY that
    if csv_blocks:
        text_out = "\n\n".join(csv_blocks).strip()  # ONLY CSV
        tables_count = len(csv_blocks)
    else:
        text_out = txt
        tables_count = 0

    return models.TextExtractionResponse(
        filename=filename,
        text=text_out,
        metadata={"type": "pdf", "pages": len(reader.pages), "tables": tables_count}
    )