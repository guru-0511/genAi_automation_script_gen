# testcase_mcp_server/services/llm_schema.py
from typing import List, Optional
from pydantic import BaseModel, Field, ValidationError, root_validator

class LLMTestCaseOut(BaseModel):
    title: str = Field(min_length=3, max_length=200)
    steps: List[str] = Field(min_items=3, max_items=12)
    expected: str = Field(min_length=5, max_length=600)

    @root_validator
    def trim_and_check(cls, values):
        title = values.get("title", "").strip()
        expected = values.get("expected", "").strip()
        steps = [s.strip() for s in values.get("steps", [])]
        if not all(steps):
            raise ValueError("All steps must be non-empty strings.")
        values["title"] = title
        values["expected"] = expected
        values["steps"] = steps
        return values

class LLMError(Exception):
    """Wrap validation/parse errors to bubble up to routes with context."""
    def __init__(self, message: str, raw: Optional[str] = None):
        super().__init__(message)
        self.raw = raw
