# testcase_mcp_server/services/req_normalize_unified.py
from typing import List, Optional, Tuple
import re, csv, io

try:
    import pandas as _pd
except Exception:
    _pd = None

try:
    from lxml import etree
except Exception:
    etree = None

from testcase_mcp_server.core import models
from testcase_mcp_server.services.table_service import extract_tables_from_text


REQ_SPLIT_RX = re.compile(
    r'(?=(?:^|\s|\n)(?:REQ[\s\-_]?[A-Z]*\d{1,5}|REQ[\s\-_]?[A-Z]+[\-\_]\d{1,5}|REQ\W))',
    flags=re.IGNORECASE
)

# keep or add this somewhere once (generic, strict REQ-* id core; no capturing groups inside)
REQ_ID_CORE = r"REQ-[A-Z0-9_]+(?:-[A-Z0-9_]+)*"   # e.g., REQ-LOGIN-001, REQ-CART-001

# STRICT ID: REQ-<LETTERS>-<DIGITS>  (e.g., REQ-LOGIN-001)
REQ_ID_RX = re.compile(r"\bREQ-[A-Z]+-\d+\b", re.IGNORECASE)

REQ_ID_STRICT = r"(REQ-[A-Z0-9_]+(?:-[A-Z0-9_]+)*)"  # e.g., REQ-LOGIN-001, REQ-CART-001

def split_title_desc_generic(text: str) -> Tuple[str, str]:
    """
    Generic splitter (no domain keywords):
      1) First strong separator among ': ', ' — ', ' – ', ' - ' (earliest wins)
      2) Else try first sentence boundary if first chunk looks like a short title (<= ~12 words)
      3) Else everything is title
    """
    t = re.sub(r"&\s*:\s*", " & ", (text or "").strip())
    t = re.sub(r"\s{2,}", " ", t)

    # 1) strong separators
    seps = [": ", " — ", " – ", " - "]
    idx = [(t.find(s), s) for s in seps if t.find(s) != -1]
    if idx:
        cut, sep = min(idx, key=lambda x: x[0])
        title = t[:cut].strip(" -—–:").rstrip(".")
        desc  = t[cut+len(sep):].strip()
        return title, desc

    # 2) sentence boundary
    m = re.search(r"[.!?;]\s+(?=[A-Z0-9(])", t)
    if m:
        first = t[:m.end()].strip()
        if len(first.split()) <= 12:
            title = first.rstrip(",.:;—–-").rstrip(".")
            desc  = t[m.end():].strip()
            return title, desc

    # 3) fallback
    return t, ""

def _extract_docx_from_text(text: str) -> List[models.RequirementOut]:
    """
    Parse DOCX *text* (not the .docx file directly).
    - Collapse whitespace
    - Chunk by strict REQ-… ID boundaries
    - Split Title/Description generically (no domain verbs)
    Returns RequirementOut(id='REQ-…', text='Title: Description')
    """
    t = re.sub(r"\s+", " ", (text or "").strip())
    # Split into chunks between REQ-… IDs
    row_rx = re.compile(rf"{REQ_ID_STRICT}\s+(.+?)(?=\s{REQ_ID_STRICT}\s|$)", re.IGNORECASE)

    outs: List[models.RequirementOut] = []
    for m in row_rx.finditer(t):
        rid = m.group(1).strip()
        rest = m.group(2).strip()

        # Special handling if the DOCX had "Title ... Description ..." labels
        # (keeps it generic; labels are common across exports)
        label = re.match(
            r"^\s*(?:Title\s*[:\-]\s*)?(?P<title>.*?)(?:\s*[,;]\s*)?(?:Description\s*[:\-]\s*(?P<desc>.+))?$",
            rest, flags=re.IGNORECASE
        )
        if label:
            title = (label.group("title") or "").strip()
            desc  = (label.group("desc")  or "").strip()
            if not desc:  # no labeled desc → use generic split
                title, desc = split_title_desc_generic(rest)
        else:
            title, desc = split_title_desc_generic(rest)

        # Cleanup
        title = re.sub(r"\s{2,}", " ", title).strip(" -—–: ").rstrip(".")
        desc  = re.sub(r"\s{2,}", " ",  desc).strip()

        core = f"{title}: {desc}" if desc else title
        core = _clean_line(core)
        if _min_words_ok(core):
            outs.append(models.RequirementOut(id=rid, text=core))

    return outs


def _extract_pdf_from_text(text: str) -> List[models.RequirementOut]:
    """
    Generic PDF text parser:
    - Collapse whitespace
    - Chunk by strict REQ-… IDs (no domain words)
    - Split Title/Description via split_title_desc_generic
    Returns RequirementOut(id='REQ-…', text='Title: Description')
    """
    t = re.sub(r"\s+", " ", (text or "").strip())
    row_rx = re.compile(rf"{REQ_ID_STRICT}\s+(.+?)(?=\s{REQ_ID_STRICT}\s|$)", re.IGNORECASE)

    outs: List[models.RequirementOut] = []
    for m in row_rx.finditer(t):
        rid = m.group(1).strip()
        rest = m.group(2).strip()

        title, desc = split_title_desc_generic(rest)

        # light cleanup
        title = re.sub(r"\s{2,}", " ", title).strip(" -—–: ").rstrip(".")
        desc  = re.sub(r"\s{2,}", " ", desc).strip()

        core = f"{title}: {desc}" if desc else title
        core = _clean_line(core)
        if _min_words_ok(core):
            outs.append(models.RequirementOut(id=rid, text=core))
    return outs


def _clean_line(s: str) -> str:
    if not s:
        return ""
    s = re.sub(r"[ \t]+", " ", s.strip())
    s = re.sub(r"^[\-\*\u2022•\u25CF\u25A0\(\)]\s*", "", s)
    s = re.sub(r"^\d+[\.\)]\s+", "", s)
    s = re.sub(r"^[A-Za-z]\)\s+", "", s)
    s = re.sub(r"\s+([,.;:])", r"\1", s)
    return s.strip()

def _min_words_ok(s: str, n: int = 3) -> bool:
    return len([w for w in s.split() if w.strip()]) >= n

def _dedupe_keep_order(items: List[str]) -> List[str]:
    seen, out = set(), []
    for x in items:
        k = re.sub(r'\s+', ' ', x.strip().lower())
        if k and k not in seen:
            seen.add(k)
            out.append(x.strip())
    return out

def _looks_like_csv(text: str) -> bool:
    sample = "\n".join(text.splitlines()[:5])
    return ("," in sample or ";" in sample or "\t" in sample) and ("\n" in text)

def _parse_csv_from_text(text: str) -> Tuple[List[str], List[List[str]]]:
    if _pd is not None:
        try:
            # auto-detect comma vs tab
            df = _pd.read_csv(io.StringIO(text), sep=None, engine="python")
            headers = [str(c) for c in df.columns.tolist()]
            rows = [[("" if _pd.isna(v) else str(v)) for v in row] for row in df.itertuples(index=False)]
            return headers, rows
        except Exception:
            pass
    try:
        sniffer = csv.Sniffer()
        dialect = sniffer.sniff(text.splitlines()[0] if text else ",")
        reader = csv.reader(io.StringIO(text), dialect=dialect)
    except Exception:
        reader = csv.reader(io.StringIO(text))
    rows_all = list(reader)
    if not rows_all: return [], []
    headers = [str(x) for x in rows_all[0]]
    rows = [[str(x) for x in r] for r in rows_all[1:]]
    return headers, rows

def _row_to_requirement_text(headers: List[str], row: List[str]) -> Optional[str]:
    cols = {h.strip().lower(): i for i, h in enumerate(headers)}
    def _get(h: str) -> str:
        i = cols.get(h, -1)
        return _clean_line(row[i]) if 0 <= i < len(row) else ""
    rid   = _get("requirement id") or _get("req id") or _get("id")
    title = _get("requirement title") or _get("title")
    desc  = _get("requirement description") or _get("description")
    parts = [p for p in [rid, title, desc] if p]
    if parts:
        return _clean_line(", ".join(parts))
    non_empty = [_clean_line(c) for c in row if _clean_line(c)]
    return _clean_line(", ".join(non_empty)) if non_empty else None


def _xml_items(root) -> List[str]:
    """
    Robust extractor for XML like:
      <Requirements>
        <Requirement>
          <Requirement_ID>...</Requirement_ID>
          <Requirement_Title>...</Requirement_Title>
          <Requirement_Description>...</Requirement_Description>
        </Requirement>
      </Requirements>
    Also tolerates different casing/underscores/spaces in tag names.
    """
    def norm_tag(s: str) -> str:
        # normalize tag names: lower, remove non-alnum (handles underscores/spaces)
        return re.sub(r"[^a-z0-9]", "", (s or "").lower())

    def norm_text(s: str) -> str:
        return " ".join(str(s or "").strip().split())

    title_keys = {"requirementtitle", "title", "name"}
    desc_keys  = {"requirementdescription", "description", "details", "detail"}

    out: List[str] = []
    seen = set()

    # Find all Requirement-like nodes
    req_nodes = root.findall(".//Requirement") or root.findall(".//requirement")
    if not req_nodes:
        # fallback: some files use <Row> or <Item> but still carry the same child tags
        req_nodes = root.findall(".//Row") + root.findall(".//row") + \
                    root.findall(".//Item") + root.findall(".//item")

    for n in req_nodes:
        # Build a map: normalized_tag -> text
        children = list(n)
        tagmap = {}
        for c in children:
            tagmap[norm_tag(getattr(c, "tag", ""))] = norm_text(getattr(c, "text", ""))

        # Try to pick title/desc by normalized tag keys
        title = ""
        desc  = ""
        for k in title_keys:
            if k in tagmap:
                title = tagmap[k]
                break
        for k in desc_keys:
            if k in tagmap:
                desc = tagmap[k]
                break

        # If nothing found via tag names, try heuristics on concatenated text
        if not (title or desc):
            body = norm_text(" ".join([norm_text((c.text or "")) for c in children]))
            # Try "Title:" / "Description:" labels if present
            m_title = re.search(r"title:\s*(.+?)(?:\s{2,}|$)", body, flags=re.I)
            m_desc  = re.search(r"description:\s*(.+)$", body, flags=re.I)
            if m_title:
                title = norm_text(m_title.group(1))
            if m_desc:
                desc = norm_text(m_desc.group(1))

        # Skip empty/header-like
        if not (title or desc):
            continue
        nt, nd = norm_text(title).lower(), norm_text(desc).lower()
        if nt in {"requirement title", "title"} and (nd in {"requirement description", "description", ""}):
            continue

        key = (nt, nd)
        if key in seen:
            continue
        seen.add(key)

        out.append(", ".join([x for x in (title, desc) if x]))

    return out


def _split_on_req_markers(text: str) -> list[str]:
    """
    Split even a single long paragraph into chunks whenever a 'REQ-*' style
    marker appears. Works when PDFs come in as one line.
    """
    t = (text or "").strip()
    if not t:
        return []
    # If no REQ pattern at all, return original as single chunk
    if not REQ_SPLIT_RX.search(t):
        return [t]

    # Split but keep markers at the start of each piece
    parts = [p.strip() for p in REQ_SPLIT_RX.split(t) if p and p.strip()]
    # Join tiny leading fragments back into the following chunk if a split
    # produced stray non-marker fragments.
    merged = []
    buf = ""
    for p in parts:
        # promote marker to start if missing
        if p.upper().startswith("REQ") or "REQ" in p[:6].upper():
            if buf:
                merged.append(buf.strip())
                buf = ""
            merged.append(p)
        else:
            buf += (" " if buf else "") + p
    if buf:
        merged.append(buf.strip())
    return merged

def _group_paragraphs_free_text(text: str) -> list[str]:
    # First, split on blank lines into paragraphs
    lines = [ln.rstrip() for ln in text.splitlines()]
    blocks, cur = [], []
    def _flush():
        nonlocal cur, blocks
        if cur:
            blocks.append(cur)
            cur = []
    for ln in lines:
        if not ln.strip():
            _flush()
        else:
            cur.append(ln)
    _flush()

    paras: list[str] = []
    for blk in blocks:
        cleaned = [_clean_line(b) for b in blk if _clean_line(b)]
        s = _clean_line(" ".join(cleaned))
        if _min_words_ok(s):
            paras.append(s)

    # If we only got 0–1 paragraphs, try splitting on REQ markers in the full text
    if len(paras) <= 1:
        for chunk in _split_on_req_markers(text):
            c = _clean_line(chunk)
            if _min_words_ok(c):
                paras.append(c)

    # Deduplicate while keeping order
    return _dedupe_keep_order(paras)

def _to_requirement_out(s: str) -> models.RequirementOut:
    """
    Convert a normalized requirement string into RequirementOut.
    Accepts forms like:
      "REQ-1234: Title …"
      "REQ_XYZ-01 - Title …"
      "Title …"                        (no ID; leaves id="")
    """
    s = (s or "").strip()
    m = re.match(r"^\s*(REQ[-_A-Z0-9]+)\s*[:\-–—]?\s*(.*)$", s, flags=re.IGNORECASE)
    if m:
        rid, rest = m.groups()
        return models.RequirementOut(id=rid.strip(), text=(rest or "").strip())
    # no visible ID — still return a valid object
    return models.RequirementOut(id="", text=s)


def normalize_requirements_unified(
    text: str,
    additional: Optional[List[str]] = None,
    source_hint: Optional[str] = None,
    strict_table_only: bool = False,
) -> List[models.RequirementOut]:
    """
    Guarantees: if a table is found -> use ONLY the table rows.
    If strict_table_only=True and no table is found -> return 0 (no paragraph inflation).
    """
    import re

    text = (text or "").strip()
    hint = (source_hint or "").lower().strip()

    # ----------------------------
    # Mode routing (updated)
    # ----------------------------
    if hint in {"csv", "xlsx"}:
        mode = "csv"
    elif hint == "xml":
        mode = "xml"
    elif hint == "txt":
        mode = "txt"
    elif hint == "pdf":
        # If _read_pdf already emitted a CSV header, route to CSV branch directly
        hdr = text.replace("\t", ",").lstrip("\ufeff").lower()
        mode = "csv" if hdr.startswith("requirement id,requirement title,requirement description") else "pdf"
    elif hint == "docx":  # fixed: was `in "docx"`
        mode = "docx"
    else:
        # Fallback auto-detect
        if text.lstrip().startswith("<") and ("</" in text or "/>" in text):
            mode = "xml"
        elif _looks_like_csv(text):
            mode = "csv"
        else:
            # Treat unknown as pdf-like (we'll try REQ-ID blocks or final paragraph fallback)
            mode = "pdf"

    req_texts: List[str] = []

    # ----------------------------
    # CSV / TSV (updated)
    # ----------------------------
    if mode == "csv":
        # 0) Trim to the actual header line first so doc titles don't become rows
        lines = (text or "").splitlines()
        for i, ln in enumerate(lines):
            low = ln.lower()
            if ("requirement id" in low
                and "requirement title" in low
                and "requirement description" in low):
                text = "\n".join(lines[i:])
                break

        # 1) Parse (ensure your _parse_csv_from_text uses sep=None, engine="python")
        headers, rows = _parse_csv_from_text(text)

        # 2) Normalize header names and locate title/desc columns
        norm = lambda s: " ".join(str(s or "").lower().split())
        hnorm = [norm(h) for h in headers]
        ti = hnorm.index("requirement title") if "requirement title" in hnorm else (1 if len(headers) > 1 else None)
        di = hnorm.index("requirement description") if "requirement description" in hnorm else (2 if len(headers) > 2 else None)

        # 3) Clean rows
        clean_rows, seen = [], set()
        for r in rows:
            # width must match header count
            if len(r) != len(headers):
                continue
            # skip duplicated header rows reappearing in data
            if all(norm(a) == norm(b) for a, b in zip(r, headers)):
                continue
            # require REQ-* in first column
            rid = str(r[0]).strip()
            if not re.match(r"^REQ[-_A-Z0-9]+$", rid, flags=re.IGNORECASE):
                continue

            # title/desc minimal signal
            title_raw = r[ti] if ti is not None and ti < len(r) else ""
            desc_raw  = r[di] if di is not None and di < len(r) else ""
            title = norm(title_raw)
            desc  = norm(desc_raw)
            if not title and not desc:
                continue

            # strong de-dup by normalized (title, desc)
            key = (title, desc)
            if key in seen:
                continue
            seen.add(key)

            # sanitize title a bit to remove stray punctuation from PDF extraction
            safe_title = re.sub(r"&\s*:\s*", " & ", str(title_raw))
            safe_title = re.sub(r"\s*[:;,]\s*", " ", safe_title)
            safe_title = re.sub(r"[:;,]+$", "", safe_title).strip()
            safe_title = re.sub(r"\s{2,}", " ", safe_title)
            safe_desc  = str(desc_raw).strip()

            # replace cleaned values back before building RequirementOut
            r_sanitized = list(r)
            if ti is not None and ti < len(r_sanitized):
                r_sanitized[ti] = safe_title
            if di is not None and di < len(r_sanitized):
                r_sanitized[di] = safe_desc

            clean_rows.append(r_sanitized)

        # 4) Build requirement strings
        for r in clean_rows:
            # s = _row_to_requirement_text(headers, r)
            rid = str(r[0]).strip()  # first col is the ID
            # sanitize fields you already computed
            raw_title = r[ti] if ti is not None and ti < len(r) else ""
            raw_desc  = r[di] if di is not None and di < len(r) else ""
            # build core "Title: Description"
            core = f"{raw_title}: {raw_desc}" if raw_desc else f"{raw_title}"
            # ✅ PREFIX the ID so downstream can parse it
            s = f"{rid} — {core}".strip(" —")
            
            s = _clean_line(s)
            if s and _min_words_ok(s):
                req_texts.append(s)

        # If CSV failed to yield rows AND strict_table_only, stop here with empty list
        if not req_texts and strict_table_only:
            return []

    # ----------------------------
    # XML (updated: strict handling)
    # ----------------------------
    elif mode == "xml" and etree is not None:
        try:
            txt = text.lstrip()
            if not txt.startswith("<"):
                req_texts = []  # returned plain text labeled as xml -> don't inflate
            else:
                root = etree.fromstring(text.encode("utf-8"))
                req_texts = _xml_items(root)
        except Exception:
            req_texts = []  # strict: don't fall back to paragraphs here
        if not req_texts and strict_table_only:
            return []

    # ----------------------------
    # TXT (try TSV/CSV first; else optional paragraph fallback)
    # ----------------------------
    elif mode == "txt":
        headers, rows = _parse_csv_from_text(text)  # sep=None, engine="python"
        if headers and rows:
            for r in rows:
                s = _row_to_requirement_text(headers, r)
                s = _clean_line(s)
                if s and _min_words_ok(s):
                    req_texts.append(s)
        elif strict_table_only:
            return []
        else:
            req_texts = _group_paragraphs_free_text(text)

    # ----------------------------
    # DOCX (prefer explicit labeling, then optional paragraph fallback)
    # ----------------------------
    elif mode == "docx":
        req_objs = _extract_docx_from_text(text)

        if req_objs:
            # Optional: pretty log in your desired format
            for i, r in enumerate(req_objs, 1):
                print(f"Extracted Requirements - R{i}: {r.id} — {r.text}")
            return req_objs

        # If you want *only* structured table/ID output for DOCX:
        if strict_table_only:
            return []

        # Fallback if nothing matched REQ-… blocks
        req_texts = _group_paragraphs_free_text(text)
        return [_to_requirement_out(s) for s in req_texts if s]

    # ----------------------------
    # PDF (updated path ordering)
    # ----------------------------
    elif mode == "pdf":
        # Use the same generic method as DOCX
        req_objs = _extract_pdf_from_text(text)

        if req_objs:
            # Optional: pretty log in your preferred format
            for i, r in enumerate(req_objs, 1):
                print(f"Extracted Requirements - R{i}: {r.id} — {r.text}")
            return req_objs

        if strict_table_only:
            return []

        # Last resort: fallback to paragraphs
        req_texts = _group_paragraphs_free_text(text)
        return [_to_requirement_out(s) for s in req_texts if s]


    # Add "additional" lines if any
    for x in (additional or []):
        xx = _clean_line(x)
        if _min_words_ok(xx):
            req_texts.append(xx)

    # ---------- Stronger requirement de-dup ----------
    # Collapse case/whitespace differences so title-only vs title+desc variants don't double-count
    seen = set()
    final: List[str] = []
    for p in (req_texts or []):
        c = _clean_line(p)
        if not c:
            continue
        key = " ".join(c.lower().split())
        if key in seen:
            continue
        seen.add(key)
        final.append(c)

    print(f"[MCP] Extracted requirements ({len(final)}):")
    for i, para in enumerate(final, 1):
      print(f"Extracted Requirements - R{i}: {para}")

    return [models.RequirementOut(id=f"R{i+1}", text=para) for i, para in enumerate(final)]
