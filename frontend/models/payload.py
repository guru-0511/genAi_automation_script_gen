from typing import List, Dict, Optional, TypedDict


class Testcase(TypedDict, total=False):
    id: str
    requirement_id: str
    title: str
    expected: str
    description: str
    preconditions: List[str]
    steps: List[str]
    default_data: Dict[str, str]
    scenario: str


class TraceRow(TypedDict):
    requirement_id: str
    testcase_ids: List[str]


class QualityScore(TypedDict, total=False):
    testcase_id: str
    requirement_id: str
    overall: int
    breakdown: Dict[str, int]
    flags: List[str]


class QualitySummary(TypedDict, total=False):
    avg_score: int
    distribution: List[int]              # 10 buckets (0–9, 10–19, …, 90–100)
    by_requirement: Dict[str, int]       # req_id -> avg score


class QualityBlock(TypedDict, total=False):
    per_testcase: List[QualityScore]
    summary: QualitySummary


class Req2ManualPayload(TypedDict, total=False):
    requirements: List[Dict]
    testcases: List[Testcase]
    traceability_matrix: List[TraceRow]
    quality: QualityBlock
    messages_for_user: List[str]


class AgentResponse(TypedDict, total=False):
    """Generic wrapper some agents use: { 'mcp_response': <payload>, ... }"""
    mcp_response: Req2ManualPayload
    error: str
