import csv
import io
import re
from typing import List
from mcp_core import models

MULTISPACE_HEADER_RX = re.compile(
    r"requirement\s*id\s{2,}requirement\s*title\s{2,}requirement\s*description",
    flags=re.IGNORECASE,
)

def _split_pipe_block(block: str) -> List[List[str]]:
    rows = []
    for ln in block.splitlines():
        ln = ln.strip()
        if not ln or not ln.startswith("|") or not ln.endswith("|"):
            continue
        parts = [p.strip() for p in ln.strip("|").split("|")]
        if any(parts):
            rows.append(parts)
    return rows

def _split_csv_block(block: str) -> List[List[str]]:
    rows = []
    for ln in block.splitlines():
        ln = ln.strip()
        if not ln:
            continue
        parts = [p.strip() for p in ln.split(",")]
        rows.append(parts)
    return rows

def _split_multispace_block(block: str) -> list[list[str]]:
    rows = []
    for ln in block.splitlines():
        ln = ln.strip()
        if not ln:
            continue
        # split on 2+ spaces
        parts = re.split(r"\s{2,}", ln)
        rows.append([p.strip() for p in parts])
    return rows

def extract_tables_from_text(text: str) -> models.TableExtractResponse:
    tables: List[models.TableItem] = []

    # Pipe-style tables
    pipe_blocks = re.findall(r"(?:^\|.*\|\s*$\n?)+", text, flags=re.MULTILINE)
    for blk in pipe_blocks:
        rows = _split_pipe_block(blk)
        if rows:
            tables.append(models.TableItem(rows=rows, confidence=0.8))

    # CSV-like blocks: lines with commas & >= 2 commas
    csv_blocks = []
    cur = []
    for line in text.splitlines():
        if line.count(",") >= 1:
            cur.append(line)
        else:
            if cur:
                csv_blocks.append("\n".join(cur))
                cur = []
    if cur:
        csv_blocks.append("\n".join(cur))

    for blk in csv_blocks:
        rows = _split_csv_block(blk)
        if rows and any(len(r) > 1 for r in rows):
            tables.append(models.TableItem(rows=rows, confidence=0.6))

    # 3) NEW: multi-space (PDF-extracted) tables
    # Find a header line that matches our three columns, then capture until a blank line
    lines = text.splitlines()
    for i, ln in enumerate(lines):
        if MULTISPACE_HEADER_RX.search(ln):
            block_lines = [ln]
            j = i + 1
            while j < len(lines) and lines[j].strip():
                block_lines.append(lines[j])
                j += 1
            block = "\n".join(block_lines)
            rows = _split_multispace_block(block)
            # Basic sanity: header + >=1 data row, >=2 columns
            if rows and len(rows) >= 2 and any(len(r) > 1 for r in rows):
                tables.append(models.TableItem(rows=rows, confidence=0.7))
            break

    return models.TableExtractResponse(tables=tables)

