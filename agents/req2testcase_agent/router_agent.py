import os
from typing import List, Optional, Tuple
from fastapi import UploadFile
import mimetypes
from agents.req2testcase_agent.services import (
    route_req2testcase_query,
    route_req2testcase_with_files,
)


class Req2TestcaseAgentRouter:
    def __init__(self):
        self.mode = os.getenv("SERVICE_MODE", "REQ2MANUAL").upper()

    async def route(self, query: str, tests_per_requirement: Optional[int] = None):
        try:
            print("📊 Routed Testcase MCP endpoint")
            result = await route_req2testcase_query(query, self.mode, tests_per_requirement=tests_per_requirement)
            # text-only path: no files
            print(f"[Router] route() got keys={list(result.keys()) if isinstance(result, dict) else type(result)}")
            return result
        except Exception as e:
            return {"error": f"❌ Router error: {e}", "service_mode": self.mode}

    async def route_with_files(self, query: str, uploads: List[UploadFile], tests_per_requirement: Optional[int] = None, figma_link: Optional[str] = None) -> dict:
        try:
            print(f"[Router] route_with_files() mode={self.mode} | qlen={len(query or '')} | files={len(uploads)} | tpr={tests_per_requirement}")
            if figma_link:
                print(f"[Router] Figma link: {figma_link}")

            # Convert UploadFile -> (filename, bytes, mime) tuples expected by services.py
            tupled_files = []
            for f in (uploads or []):
              raw = await f.read()
              mime = f.content_type or mimetypes.guess_type(f.filename)[0] or "application/octet-stream"
              tupled_files.append((f.filename, raw, mime))

            result = await route_req2testcase_with_files(
                query,
                tupled_files,
                tests_per_requirement,
                figma_link
            )
            print(f"[Router] route_with_files() got keys={list(result.keys()) if isinstance(result, dict) else type(result)}")
            return result
        except Exception as e:
            return {"error": f"❌ Router error (files): {e}", "service_mode": self.mode}
