# frontend/tabs/tab_playwright.py
from __future__ import annotations

import io
import time
import json
import zipfile
import datetime as dt
import streamlit as st
import pandas as pd
from frontend.services.playwright_agent import call_playwright_agent 

TAB_NS = "playwright"
RESULT_KEY = f"{TAB_NS}_submit"

# Provide the Playwright agent endpoint here (tab owns it, per your requirement)
AGENT_URL = "http://localhost:8003/agent/upload"

def _zip_bytes(files_out: list[dict]) -> bytes:
    """Create an in-memory ZIP from [{path, content}, ...]."""
    mem_zip = io.BytesIO()
    with zipfile.ZipFile(mem_zip, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
        for f in files_out or []:
            path = (f.get("path") or "file.txt").lstrip("./")
            content = f.get("content") or ""
            zf.writestr(path, content)
    mem_zip.seek(0)
    return mem_zip.getvalue()
def render_tab_playwright():
    st.subheader("Convert Manual Test Cases → Playwright Automation (JS, POM)")

    FLASH_KEY = f"{TAB_NS}_flash"
    if st.session_state.get(FLASH_KEY):
        st.success(st.session_state.pop(FLASH_KEY))

    # ---------- Form ----------
    with st.form(key=f"{TAB_NS}_form"):
        uploaded_files = st.file_uploader(
            "Upload Manual Test Cases file(s)",
            type=["txt", "docx", "pdf", "csv", "xlsx", "xml"],
            accept_multiple_files=True,  # ✅ allow 0/1/many
            help="You can upload none (paste only), one, or multiple files.",
            key=f"{TAB_NS}_files",
        )

        # No base_url / include_json controls (as requested)
        mtc_text = st.text_area(
            "Or paste manual test cases here:",
            height=200,
            help="Optional free text. Works alone or combined with uploads.",
            key=f"{TAB_NS}_mtc_text",
        )

        submitted = st.form_submit_button("🎭 Generate Playwright Code")

    # ---------- Submit handler ----------
    if submitted:
        if not uploaded_files and not mtc_text.strip():
            st.warning("⚠️ Please upload at least one file or paste some text.")
            return

        # Build uploads list properly for 0/1/many
        uploads = []
        for f in uploaded_files or []:
            uploads.append((f.name, f.read(), f.type or "application/octet-stream"))

     
        print("StatReload detected changes in 'frontend/tabs/tab_playwright.py'. Reloading...")
        print(f"▶️ Sending request to testcase2playwright_agent ({AGENT_URL})")
        print(f"   - files: {[u[0] for u in uploads] or 'none'}")
        print(f"   - text length: {len(mtc_text.strip()) if mtc_text else 0} chars")

        with st.spinner("Generating Playwright test code…"):
            t0 = time.perf_counter()
            result = call_playwright_agent(
                agent_url=AGENT_URL,     # ✅ passed from the tab
                query=mtc_text or "",
                files=uploads,
            )
            elapsed = time.perf_counter() - t0
            print(f"⬅️ Response received in {elapsed:.2f}s")

        if isinstance(result, dict) and "error" in result:
            st.error(result["error"])
            print(f"❌ Error: {result['error']}")
            # Show raw response for debugging
            st.markdown("#### Raw Response")
            st.code(json.dumps(result, indent=2), language="json")
            return

        # Normalize expected shape
        agent_resp = result.get("agent_response") or result
        playwright_code = (
            agent_resp.get("playwright_code")
            or agent_resp.get("code")
            or ""  # could also stitch from files[] if desired
        )
        files_out = agent_resp.get("files", [])
        notes = agent_resp.get("notes", [])

        print(f"   - files: {len(files_out)} generated")
        print(f"   - notes: {len(notes)} message(s)")

        st.session_state[RESULT_KEY] = {
            "playwright_code": playwright_code,
            "files": files_out,
            "notes": notes,
        }
        st.success("✅ Playwright test code generated")

    # ---------- Results rendering ----------
    payload = st.session_state.get(RESULT_KEY)
    code = ""
    files_out = []
    notes = []

    if payload:
        code = payload.get("playwright_code") or ""
        files_out = payload.get("files") or []
        notes = payload.get("notes") or []

        # Preview
        st.markdown("#### Generated Playwright Test (preview)")
        if code:
            st.code(code, language="javascript")
        else:
            st.info("No preview available. Expand files below to view contents.")

        # Files
        if files_out:
            st.markdown("### 📁 Generated Files")
            for f in files_out:
                path = (f.get("path") or "").strip()
                content = f.get("content") or ""
                with st.expander(f"📄 {path}", expanded=False):
                    low = path.lower()

                    # JSON: show tree + optional table for testcases.json
                    if low.endswith(".json"):
                        try:
                            data = json.loads(content)
                            st.json(data, expanded=False)
                            if low.endswith("e2e/data/testcases.json"):
                                try:
                                    df = pd.DataFrame(data)
                                    st.markdown("##### Preview as table")
                                    st.dataframe(df, use_container_width=True, hide_index=True)
                                except Exception:
                                    pass
                        except Exception:
                            # pretty-print fallback
                            try:
                                pretty = json.dumps(json.loads(content), ensure_ascii=False, indent=2)
                                st.code(pretty, language="json")
                            except Exception:
                                st.code(content, language="json")
                        continue

                    # Non-JSON: choose language for highlighting
                    lang = "text"
                    if low.endswith(".js"):
                        lang = "javascript"
                    elif low.endswith(".ts"):
                        lang = "typescript"
                    elif low.endswith(".md"):
                        lang = "markdown"
                    elif low.endswith(".yml") or low.endswith(".yaml"):
                        lang = "yaml"
                    elif low.endswith(".py"):
                        lang = "python"
                    elif low.endswith(".txt"):
                        lang = "text"

                    st.code(content or "(empty)", language=lang)

        # Notes
        if notes:
            st.markdown("### 📝 Notes")
            for n in notes:
                st.write(n)

        # ZIP download
        if files_out:
            st.markdown("#### Downloads")

            # Create ZIP for download
            zip_bytes = _zip_bytes(files_out)
            ts = dt.datetime.now().strftime("%Y%m%d-%H%M%S")

            st.download_button(
                "⬇️ Download Project (zip)",
                data=zip_bytes,
                file_name=f"playwright-project-{ts}.zip",
                mime="application/zip",
                key=f"{TAB_NS}_download_zip",
            )

        # ---- Clear Results button below everything ----
        st.divider()
        if st.button("🧹 Clear Results", type="secondary", key=f"{TAB_NS}_clear"):
            st.session_state.pop(RESULT_KEY, None)
            st.session_state[FLASH_KEY] = "Results cleared!"
            st.rerun()
    else:
        # Nothing to show yet
        st.info("📄 Upload a testcases file or enter text above to generate Playwright code.")
