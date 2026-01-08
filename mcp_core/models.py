from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field

# ---- IO (kept minimal so your file endpoints continue to work if you need them) ----
class FileReadResponse(BaseModel):
    filename: str
    bytes: str
    size: int
    mime: str

class TextExtractionResponse(BaseModel):
    filename: str
    text: str
    metadata: Dict[str, Any] = Field(default_factory=dict)

class OcrExtractRequest(BaseModel):
    bytes_b64: str

class OcrExtractResponse(BaseModel):
    text: str

# ---- Req → Testcases (UI/export-shaped rows) ----
class TestcaseRow(BaseModel):
    # field aliases match your Streamlit grid/export headers exactly
    key: str = Field(alias="Key")
    version: str = Field(alias="Version")
    title: str = Field(alias="Title")
    description: str = Field(alias="Description")
    precondition: str = Field(alias="Pre-condition")
    datasets: str = Field(alias="Datasets/Examples")
    bdd_keyword: str = Field(alias="BDD Keyword")
    steps: str = Field(alias="Steps")
    data: str = Field(alias="Data")
    expected_result: str = Field(alias="Expected Result")
    folder: str = Field(alias="Folder")
    requirements: str = Field(alias="Requirements")
    owner: str = Field(alias="Owner")
    priority: str = Field(alias="Priority")
    status: str = Field(alias="Status")
    type: str = Field(alias="Type")
    release: str = Field(alias="Release")
    component: str = Field(alias="Component")
    estimated_effort_mins: str = Field(alias="Estimated Effort(in mins)")
    tags: str = Field(alias="Tags")
    automation_status: str = Field(alias="Automation Status")
    automation_owner: str = Field(alias="Automation Owner")
    automation_key: str = Field(alias="Automation Key")

    class Config:
        populate_by_name = True
        json_encoders = {}

class RequirementOut(BaseModel):
    id: str
    text: str

class Req2ManualRequest(BaseModel):
    requirements_text: str
    additional_requirements: Optional[List[str]] = None
    source_hint: Optional[str] = None  # "csv" | "xlsx" | "xml" | "pdf" | "docx" | "txt"
    tests_per_requirement: int = 2  # <--- default
    strict_table_only: Optional[bool] = False  # if True, only table-based extraction (no paragraph guesswork)
    figma_link: Optional[str] = None  # Optional Figma design link for visual context

class Req2ManualResponse(BaseModel):
    # Keep it light: only what the UI needs
    requirements: List[RequirementOut]
    testcases: List[TestcaseRow]
    iteration: int = 1
    messages_for_user: List[str] = Field(default_factory=list)
    quality: Optional[Dict[str, Any]] = None

class TextExtractionResponse(BaseModel):
    filename: str
    text: str
    metadata: Dict[str, Any] = {}

class FileReadResponse(BaseModel):
    filename: str
    bytes: str
    size: int
    mime: str

class TableItem(BaseModel):
    rows: List[List[str]]
    confidence: float = 1.0

class TableExtractResponse(BaseModel):
    tables: List[TableItem] = Field(default_factory=list)
      
# New accuracy models
class TestcaseScore(BaseModel):
    testcase_id: str
    requirement_id: str
    overall: int              # 0..100
    breakdown: Dict[str, int] # e.g. {"trace":20, "steps":12, ...}
    flags: List[str]

class AccuracySummary(BaseModel):
    avg_score: int
    distribution: List[int]         # 10 buckets (0–9,10–19,...,90–100)
    by_requirement: Dict[str, int]  # req_id -> avg score
