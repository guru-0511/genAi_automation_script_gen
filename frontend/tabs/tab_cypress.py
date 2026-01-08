from __future__ import annotations
import io, time, json, zipfile, datetime as dt
import streamlit as st
import pandas as pd
from frontend.services.cypress_agent import call_cypress_agent

TAB_NS = "cypress"
RESULT_KEY = f"{TAB_NS}_submit"

# Point to your Cypress agent upload endpoint
AGENT_URL = "http://localhost:8002/agent/upload"

def _zip_bytes(files_out: list[dict]) -> bytes:
    mem_zip = io.BytesIO()
    with zipfile.ZipFile(mem_zip, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
        for f in files_out or []:
            path = (f.get("path") or "file.txt").lstrip("./")
            content = f.get("content") or ""
            zf.writestr(path, content)
    mem_zip.seek(0)
    return mem_zip.getvalue()

def render_tab_cypress():
    st.subheader("Convert Manual Test Cases → Cypress Automation (JS, POM)")

    FLASH_KEY = f"{TAB_NS}_flash"
    if st.session_state.get(FLASH_KEY):
        st.success(st.session_state.pop(FLASH_KEY))

    with st.form(key=f"{TAB_NS}_form"):
        uploaded_files = st.file_uploader(
            "Upload Manual Test Cases file(s)",
            type=["txt", "docx", "pdf", "csv", "xlsx", "xml"],
            accept_multiple_files=True,
            help="You can upload none (paste only), one, or multiple files.",
            key=f"{TAB_NS}_files",
        )

        mtc_text = st.text_area(
            "Or paste manual test cases here:",
            height=200,
            help="Optional free text. Works alone or combined with uploads.",
            key=f"{TAB_NS}_mtc_text",
        )

        submitted = st.form_submit_button("⚡ Generate Cypress Code")

    if submitted:
        if not uploaded_files and not mtc_text.strip():
            st.warning("⚠️ Please upload at least one file or paste some text.")
            return

        uploads = []
        for f in uploaded_files or []:
            uploads.append((f.name, f.read(), f.type or "application/octet-stream"))

        print(f"▶️ Sending request to testcase2cypress_agent ({AGENT_URL})")
        print(f"   - files: {[u[0] for u in uploads] or 'none'}")
        print(f"   - text length: {len(mtc_text.strip()) if mtc_text else 0} chars")

        with st.spinner("Generating Cypress test code…"):
            t0 = time.perf_counter()
            result = call_cypress_agent(
                agent_url=AGENT_URL,
                query=mtc_text or "",
                files=uploads,
            )
            elapsed = time.perf_counter() - t0
            print(f"⬅️ Response received in {elapsed:.2f}s")

        if isinstance(result, dict) and "error" in result:
            st.error(result["error"])
            st.markdown("#### Raw Response")
            st.code(json.dumps(result, indent=2), language="json")
            return

        agent_resp = result.get("agent_response") or result
        cypress_code = agent_resp.get("cypress_code") or agent_resp.get("code") or ""
        files_out = agent_resp.get("files", [])
        notes = agent_resp.get("notes", [])

        st.session_state[RESULT_KEY] = {
            "cypress_code": cypress_code,
            "files": files_out,
            "notes": notes,
        }
        st.success("✅ Cypress test code generated")

    payload = st.session_state.get(RESULT_KEY)
    if payload:
        code = payload.get("cypress_code") or ""
        files_out = payload.get("files") or []
        notes = payload.get("notes") or []

        st.markdown("#### Generated Cypress Test (preview)")
        if code:
            st.code(code, language="javascript")
        else:
            st.info("No preview available. Expand files below to view contents.")

        if files_out:
            st.markdown("### 📁 Generated Files")
            for f in files_out:
                path = (f.get("path") or "").strip()
                content = f.get("content") or ""
                with st.expander(f"📄 {path}", expanded=False):
                    low = path.lower()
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
                            try:
                                pretty = json.dumps(json.loads(content), ensure_ascii=False, indent=2)
                                st.code(pretty, language="json")
                            except Exception:
                                st.code(content, language="json")
                        continue

                    lang = "text"
                    if low.endswith(".js"):   lang = "javascript"
                    elif low.endswith(".ts"): lang = "typescript"
                    elif low.endswith(".md"): lang = "markdown"
                    elif low.endswith(".yml") or low.endswith(".yaml"): lang = "yaml"
                    elif low.endswith(".py"): lang = "python"
                    elif low.endswith(".txt"): lang = "text"
                    st.code(content or "(empty)", language=lang)

        if notes:
            st.markdown("### 📝 Notes")
            for n in notes:
                st.write(n)

        if files_out:
            st.markdown("#### Downloads")
            zip_bytes = _zip_bytes(files_out)
            ts = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
            st.download_button(
                "⬇️ Download Project (zip)",
                data=zip_bytes,
                file_name=f"cypress-project-{ts}.zip",
                mime="application/zip",
                key=f"{TAB_NS}_download_zip",
            )

        st.divider()
        if st.button("🧹 Clear Results", type="secondary", key=f"{TAB_NS}_clear"):
            st.session_state.pop(RESULT_KEY, None)
            st.session_state[FLASH_KEY] = "Results cleared!"
            st.rerun()
    else:
        st.info("📄 Upload a testcases file or enter text above to generate Cypress code.")
