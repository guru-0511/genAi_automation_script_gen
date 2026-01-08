from fastapi import FastAPI, UploadFile, File, Form
from pydantic import BaseModel
from typing import List
from dotenv import load_dotenv
from agents.req2testcase_agent.router_agent import Req2TestcaseAgentRouter

# Load environment variables from .env file
load_dotenv()

# -----------------------------------------
# ✅ Initialize FastAPI app and router
# -----------------------------------------
app = FastAPI(title="Req2Testcase Agent")
router_agent = Req2TestcaseAgentRouter()

# -----------------------------------------
# ✅ A2A Request Model (unchanged)
# -----------------------------------------
class A2ARequest(BaseModel):
    query: str = ""  # Streamlit sends extracted text here,

# -----------------------------------------
# ✅ Single /agent endpoint (unchanged signature)
# -----------------------------------------   
@app.post("/agent")
async def handle_agent_request(
    request: A2ARequest,
    tests_per_requirement: int = Form(default=2)
):
    """
    Text-only path (optional tpr via form). Useful for quick tests without files.
    """
    try:
        print(f"[req2testcase] /agent text-only | qlen={len(request.query)} | tpr={tests_per_requirement}")
        result = await router_agent.route(request.query, tests_per_requirement)
        print(f"Test Case MCP Server Response: {result}")
        return {
            "agent": "req2testcase_agent", 
            "query_received": request.query, 
            "mcp_response": result
        }
    except Exception as e:
        return {
            "agent": "req2testcase_agent", 
            "query_received": request.query, 
            "error": str(e)
        }


@app.post("/agent/upload")
async def handle_agent_upload(
    query: str = Form(""),
    tests_per_requirement: int = Form(2),
    figma_link: str = Form(""),
    files: List[UploadFile] = File([]),
):
    """
    Multipart path: one or many files + optional free-text + tpr + figma_link.
    """
    try:
        print(f"[req2testcase] /agent/upload | qlen={len(query or '')} | files={len(files or [])} | tpr={tests_per_requirement}")
        if figma_link:
            print(f"[req2testcase] Figma link received: {figma_link}")
        result = await router_agent.route_with_files(query, files, tests_per_requirement, figma_link)

        print(f"Test Case MCP Server Response: {result}")
        return {
            "agent": "req2testcase_agent",
            "query_received": query,
            "mcp_response": result
        }
    except Exception as e:
        return {
            "agent": "req2testcase_agent",
            "query_received": query,
            "error": str(e)
        }

