from fastapi import FastAPI, UploadFile, File, Form
from pydantic import BaseModel
from typing import List
from agents.testcase2playwright_agent.router_agent import Testcase2PlaywrightRouter

# ✅ Initialize FastAPI app and router (same as your other agent)
app = FastAPI(title="Testcase → Playwright Agent")
router_agent = Testcase2PlaywrightRouter()

class A2ARequest(BaseModel):
    text: str = ""   # Streamlit sends extracted text here

@app.post("/agent")
async def handle_agent_request(
    request: A2ARequest,
):
    """
    Text-only path (matches your existing tab_playwright form post).
    """
    try:
        print(f"[t2p] /agent text-only | qlen={len(request.text or '')}")
        result = await router_agent.route_text_only(request.text or "")
        print(f"[t2p] Response keys={list(result.keys()) if isinstance(result, dict) else type(result)}")
        return {
            "agent": "testcase2playwright_agent",
            "query_received": request.text,
            "agent_response": result,              # <-- contains 'playwright_code'
        }
    except Exception as e:
        return {
            "agent": "testcase2playwright_agent",
            "query_received": request.text,
            "error": str(e),
        }

@app.post("/agent/upload")
async def handle_agent_upload(
    query: str = Form(""),
    files: List[UploadFile] = File(default_factory=list),
):
    """
    Multipart path: one or many files + optional free-text.
    """
    try:
        print(f"[t2p] /agent/upload | qlen={len(query or '')} | files={len(files or [])}")
        result = await router_agent.route_with_files(query, files)
        print(f"[t2p] Upload response keys={list(result.keys()) if isinstance(result, dict) else type(result)}")
        return {
            "agent": "testcase2playwright_agent",
            "query_received": query,
            "agent_response": result,              # <-- contains 'playwright_code'
        }
    except Exception as e:
        return {
            "agent": "testcase2playwright_agent",
            "query_received": query,
            "error": str(e),
        }
