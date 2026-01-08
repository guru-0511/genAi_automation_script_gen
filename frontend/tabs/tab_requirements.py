import streamlit as st
from frontend.services.testcase_agent import call_agent_multipart
from services.normalize import normalize_agent_payload
from frontend.components.accuracy import render_accuracy
from frontend.components.downloads import render_downloads
from frontend.utils.frames import df_testcases, TESTCASE_HEADERS

TAB_NS = "reqmanual"
RESULT_KEY = f"{TAB_NS}_result"

def render_tab_requirements():
    st.subheader("Convert Requirements → Manual Test Cases")

    FLASH_KEY = f"{TAB_NS}_flash"

    # show and clear any flash message from the previous run
    if st.session_state.get(FLASH_KEY):
        st.success(st.session_state.pop(FLASH_KEY))
               
    with st.form(key=f"{TAB_NS}_form"):
        uploaded_files = st.file_uploader(
            "Upload Requirement Files (0, 1, or many)",
            type=["txt","docx","pdf","csv","xlsx","xml"],
            accept_multiple_files=True,
            help="Leave empty if you want to generate from free-text only.",
            key=f"{TAB_NS}_files",
        )

        figma_link = st.text_input(
            "Figma Design Link (optional)",
            placeholder="https://www.figma.com/design/... or https://www.figma.com/file/...",
            help="Paste a Figma link to include design context OR generate test cases directly from the design (no requirements needed).",
            key=f"{TAB_NS}_figma_link",
        )

        tpr = st.number_input(
            "Test cases per requirement",
            min_value=1, max_value=10, value=2, step=1,
            help="How many manual test cases should be generated per requirement?",
            key=f"{TAB_NS}_tpr",
        )

        req_text = st.text_area(
            "Additional requirement context (optional)",
            height=200,
            help="Optional free text. Works alone (no files) or combined with uploaded files.",
            key=f"{TAB_NS}_req_text",
        )

        submitted = st.form_submit_button("Generate Manual Test Cases")

    if submitted:
        # Allow submission if: files OR text OR figma_link
        has_files = uploaded_files and len(uploaded_files) > 0
        has_text = req_text and req_text.strip()
        has_figma = figma_link and figma_link.strip()

        if not has_files and not has_text and not has_figma:
            st.warning("⚠️ Please upload at least one file, enter some text, OR provide a Figma link.")
            return

        uploads = [(f.name, f.read(), f.type) for f in (uploaded_files or [])]

        print(f"Streamlit sending request to Req2Testcase Agent:")

        # Prepare extra form data
        extra_form = {"tests_per_requirement": str(tpr)}
        if figma_link and figma_link.strip():
            extra_form["figma_link"] = figma_link.strip()
            print(f"Including Figma link: {figma_link.strip()}")

        with st.spinner("Generating test cases..."):
            result = call_agent_multipart(
                url="http://localhost:8001/agent/upload",
                query=req_text or "",
                files=uploads,                                # 0, 1, or many
                extra_form=extra_form
            )

        print(f"Req2Testcase Agent Response: {result}")

        if "error" in result:
            st.error(result["error"])
            return

        payload = normalize_agent_payload(result)
        st.session_state[RESULT_KEY] = payload
        st.success(f"Generated {len(payload.get('testcases', []))} test cases.")

    payload = st.session_state.get(RESULT_KEY)
    if not payload:
        st.info("📄 Upload a requirement file or enter requirement text above to generate manual test cases.")
        return

    tcs = payload.get("testcases") or []
    df = df_testcases(tcs)

    st.markdown("### Manual Test Cases")
    st.markdown("""
    <style>
    [data-testid="stDataFrame"] div, [data-testid="stDataEditor"] div {
      white-space: pre-wrap !important;
    }
    </style>
    """, unsafe_allow_html=True)

    st.dataframe(
        df,
        use_container_width=True,
        hide_index=True,
        column_order=TESTCASE_HEADERS,
    )

    st.markdown("#### 🎯 Test Accuracy")
    render_accuracy(payload)

    st.markdown("#### Downloads")
    render_downloads(payload, filename_prefix="generated")

    # ------------- new Clear Results button ----------------
    if payload:  # only show when there are results
        st.divider()
        if st.button("🧹 Clear Results", type="secondary"):
            st.session_state.pop(RESULT_KEY, None)
            st.session_state[f"{TAB_NS}_flash"] = "Results cleared!"
            st.rerun()
