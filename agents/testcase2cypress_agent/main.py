from fastapi import FastAPI, UploadFile, File, Form
from pydantic import BaseModel
from typing import List
from agents.testcase2cypress_agent.router_agent import Testcase2CypressRouter

app = FastAPI(title="Testcase → Cypress Agent")
router_agent = Testcase2CypressRouter()

class A2ARequest(BaseModel):
    text: str = ""   # Streamlit sends extracted text here (paste-only path)

@app.post("/agent")
async def handle_agent_request(request: A2ARequest):
    """
    Text-only path (paste cases instead of uploading).
    """
    try:
        print(f"[t2c] /agent text-only | qlen={len(request.text or '')}")
        result = await router_agent.route_text_only(request.text or "")
        print(f"[t2c] Response keys={list(result.keys()) if isinstance(result, dict) else type(result)}")
        return {
            "agent": "testcase2cypress_agent",
            "query_received": request.text,
            "agent_response": result,  # <-- contains 'cypress_code'
        }
    except Exception as e:
        return {
            "agent": "testcase2cypress_agent",
            "query_received": request.text,
            "error": str(e),
        }

@app.post("/agent/upload")
async def handle_agent_upload(
    query: str = Form(""),
    files: List[UploadFile] = File(default_factory=list),
):
    """
    Multipart path: one or many files + optional free-text query.
    """
    try:
        print(f"[t2c] /agent/upload | qlen={len(query or '')} | files={len(files or [])}")
        result = await router_agent.route_with_files(query, files)
        print(f"[t2c] Upload response keys={list(result.keys()) if isinstance(result, dict) else type(result)}")
        return {
            "agent": "testcase2cypress_agent",
            "query_received": query,
            "agent_response": result,  # <-- contains 'cypress_code'
        }
    except Exception as e:
        return {
            "agent": "testcase2cypress_agent",
            "query_received": query,
            "error": str(e),
        }
