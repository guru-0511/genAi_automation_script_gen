from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from testcase_mcp_server.routes import router
from mcp_core.config import settings
import uvicorn

def create_app() -> FastAPI:
    app = FastAPI(
        title="req2testcase-mcp-server",
        version=settings.VERSION,
        description="Minimal MCP: Requirements → Test Cases (UI/export shaped).",
    )
    app.include_router(router)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=[ "http://localhost", "http://localhost:3000", "http://127.0.0.1", "http://127.0.0.1:3000" ],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.get("/health")
    def health():
        return {"ok": True, "version": settings.VERSION}

    return app

app = create_app()

if __name__ == "__main__":   
    uvicorn.run("main:app", host="0.0.0.0", port=8004, reload=True)
