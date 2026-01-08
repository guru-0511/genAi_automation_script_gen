import mimetypes
from typing import List
from fastapi import UploadFile
from agents.testcase2cypress_agent.services import (
    route_text_to_cypress_codegen,
    route_files_to_cypress_codegen,
)

class Testcase2CypressRouter:
    def __init__(self):
        pass

    async def route_text_only(self, text: str) -> dict:
        """
        For simple paste-in cases; goes straight to codegen.
        """
        try:
            print("[Router] route_text_only()")
            result = await route_text_to_cypress_codegen(text or "")
            return result
        except Exception as e:
            return {"error": f"❌ Router error (text): {e}"}

    async def route_with_files(self, query: str, uploads: List[UploadFile]) -> dict:
        """
        For uploads (xlsx/docx/pdf/csv/xml/txt) → typed readers → aggregate → codegen.
        """
        try:
            tupled = []
            for f in (uploads or []):
                raw = await f.read()
                mime = f.content_type or mimetypes.guess_type(f.filename)[0] or "application/octet-stream"
                tupled.append((f.filename, raw, mime))

            result = await route_files_to_cypress_codegen(query or "", tupled)
            return result
        except Exception as e:
            return {"error": f"❌ Router error (files): {e}"}
