# """
# Help tab for the GenAI QA Multi‑Agent Streamlit app.
# This module is intentionally self‑contained and read‑only.
# It explains:
#   1) How to generate Manual Tests from Requirements (upload format + scenarios)
#   2) How to generate Cypress/Playwright tests from Manual Tests
#   3) After download: where to edit and what to change
#   4) How to run locally (agents, UI, runners)
#   5) FAQ & Troubleshooting

# Add to streamlit_app.py as the fourth tab (see patch instructions in PR or README).
# """
# import streamlit as st

# def render_tab_help():
#     st.title("Help & How-To • Test Generation")

#     tabs = st.tabs([
#         "1) Generate Tests",
#         "2) Generate Automation Project",
#         "3) Manual Intervention Checklist",
#         "4) Run Locally",
#         "FAQ & Troubleshooting"
#     ])

#     # ---------------------- 1) Generate Tests ----------------------
#     with tabs[0]:
#         st.header("Generate Tests (from manual cases)")
#         st.markdown("""
# This tool turns your **manual test cases** (Excel/CSV/JSON/Markdown text) into a runnable automation project.

# **Inputs we accept**
# - **Excel (.xlsx)** – preferred. Use a sheet named **`Test Cases`** (or we auto-detect close matches).
# - **CSV** – with headers similar to the Excel format.
# - **Raw text/JSON** – a JSON array of cases.

# **Recommended Columns**
# - `S.No` (number)  
# - `Key` (e.g., TC1, TC2)  
# - `Title`  
# - `Steps` (multi-line)  
# - `Expected Result`  
# - `Data` (JSON/object or `k=v; k2=v2`)  
# - `Folder` / `Feature` (for grouping)  
# - `Requirements` (optional)
# """)

#         with st.expander("📄 Example JSON row", expanded=False):
#             st.code("""{
#   "S.No": 5,
#   "Key": "TC5",
#   "Title": "Add Product to Cart",
#   "Steps": "1. Login\\n2. Go to Products\\n3. Add item to cart\\n4. Open cart",
#   "Expected Result": "Item appears in cart",
#   "Data": { "productId": "12345" },
#   "Folder": "Cart",
#   "Requirements": "R3"
# }""", language="json")

#         st.subheader("How to start generation")
#         st.markdown("""
# **Option A: Upload**
# 1. Go to **Upload** in the app.
# 2. Select your `.xlsx` (or `.csv`) file.
# 3. (Optional) Add notes/hints (e.g., base URL, login path).
# 4. Click **Generate**.

# **Option B: Paste JSON/Text**
# 1. Switch to **Text** mode.
# 2. Paste a JSON array or freeform description.
# 3. Click **Generate**.
# """)

#     # ---------------------- 2) Generate Automation Project ----------------------
#     with tabs[1]:
#         st.header("Generate Automation Project (Cypress or Playwright)")
#         st.markdown("""
# Choose your framework in the UI: **Cypress** or **Playwright**.

# The agent produces a complete project with:
# - **Specs** grouped by `Folder` → `Feature` → `Requirements` → `default`
# - **Page Objects (POM)**
# - **Fixtures** (`testData.json`) containing **only** the `Data` field per test case
# - **Traceability file** (`e2e/data/testcases.json`) with full normalized rows
# - **Config** and **README** with run steps
# """)

#         st.subheader("Naming conventions")
#         st.markdown("""
# **Playwright (JS, ESM)**
# - Spec files: `e2e/tests/<groupInLowerCamel>.spec.js`
#   - e.g. `passwordReset.spec.js`, `contactForm.spec.js`, `userAuthenticationAndCartFunctionality.spec.js`
# - Page Objects: `e2e/pages/<PageName>.js` (e.g. `CartPage.js`) and always imported with the **`.js`** extension.
# - JSON imports: `import testData from '../fixtures/testData.json' assert { type: 'json' }`.

# **Cypress (JS, ESM)**
# - Spec files: `cypress/e2e/tests/<group>.spec.js`
# - Page Objects: `cypress/e2e/pages/<PageName>.js`
# - Fixtures auto-written to `cypress/fixtures/testData.json`
# """)

#         st.subheader("What the agent guarantees")
#         st.markdown("""
# - **One spec per group** with one test per row (no loops).
# - Each test title is **`<Key> - <Title>`** (fallback to `TC<S.No>`).
# - `testData.json` has **only** the `Data` payload per test case.
# - Missing POMs referenced by specs are auto-created with safe skeletons (`// TODO: confirm locator`).
# """)

#     # ---------------------- 3) Manual Intervention Checklist ----------------------
#     with tabs[2]:
#         st.header("Manual Intervention (before running)")
#         st.markdown("These are the few places you **must** review/adjust:")

#         st.markdown("#### 1. Base URL / Routes")
#         st.code("""# Playwright: playwright.config.js
# export default defineConfig({
#   testDir: './e2e/tests',
#   use: {
#     baseURL: process.env.BASE_URL || 'http://localhost:3000'
#   }
# });
# # Cypress: cypress.config.js
# export default {
#   e2e: {
#     baseUrl: process.env.BASE_URL || 'http://localhost:3000',
#   }
# };""", language="javascript")

#         st.markdown("#### 2. Auth flows / sessions")
#         st.markdown("""
# - If your app needs login, ensure the **login path** is correct.
# - Implement or update any `login` helper (Playwright fixture, Cypress command).
# """)

#         st.markdown("#### 3. Locators marked TODO")
#         st.markdown("""
# - The agent prefers `getByRole`/`getByTestId`/`findByLabelText` etc.
# - Any `// TODO: confirm locator` should be replaced with the real selector.
# """)

#         st.markdown("#### 4. Test data & secrets")
#         st.markdown("""
# - Check `testData.json` for placeholder values.
# - Do **not** hardcode secrets. Use env vars or a secret manager.
# """)

#         st.markdown("#### 5. Flaky waits")
#         st.markdown("""
# - Replace brittle `wait`/`timeout` patterns with **explicit expectations** or **network/locator** waits.
# """)

#         st.markdown("#### 6. Grouping & naming")
#         st.markdown("""
# - If grouping looks off, adjust `Folder`/`Feature`/`Requirements` in your source data and regenerate.
# """)

#     # ---------------------- 4) Run Locally ----------------------
#     with tabs[3]:
#         st.header("Run Locally")

#         col1, col2 = st.columns(2)
#         with col1:
#             st.subheader("▶️ Playwright")
#             st.code("""# in the generated Playwright project
# npm install
# npx playwright install

# # headless
# npm test

# # headed / debug
# npx playwright test --headed
# npx playwright test --debug

# # run a single spec
# npx playwright test e2e/tests/passwordReset.spec.js

# # show the last report
# npx playwright show-report""", language="bash")

#         with col2:
#             st.subheader("▶️ Cypress")
#             st.code("""# in the generated Cypress project
# npm install

# # interactive runner
# npx cypress open

# # headless
# npm test

# # run a single spec
# npx cypress run --spec "cypress/e2e/tests/cart.spec.js" """, language="bash")

#         with st.expander("Where to find files"):
#             st.markdown("""
# - **Specs**  
#   - Playwright: `e2e/tests/*.spec.js`  
#   - Cypress: `cypress/e2e/tests/*.spec.js`  
# - **Page Objects**  
#   - Playwright: `e2e/pages/*.js`  
#   - Cypress: `cypress/e2e/pages/*.js`  
# - **Fixtures (Data only)**  
#   - Playwright: `e2e/fixtures/testData.json`  
#   - Cypress: `cypress/fixtures/testData.json`  
# - **Traceability (full rows)**  
#   - Playwright: `e2e/data/testcases.json`  
#   - Cypress: `e2e/data/testcases.json`
# """)

#     # ---------------------- FAQ & Troubleshooting ----------------------
#     with tabs[4]:
#         st.header("FAQ & Troubleshooting")

#         st.markdown("**Q: Specs or POMs are missing (e.g., `CartPage.js`)?**")
#         st.markdown("""
# - Ensure your **group** contains a test case referencing Cart (Folder/Feature = `Cart`) so a spec is generated.
# - The agent creates a POM for every page that a spec **imports**. If you manually add imports, a matching POM is output during generation.
# - If you changed grouping after generation, **regenerate** so names and files line up.
# """)

#         st.markdown("**Q: Fixture has metadata (Title/Steps) instead of only Data?**")
#         st.markdown("""
# - The agent enforces **Data-only** fixtures. If you edited files by hand, delete `testData.json` and **regenerate**.
# """)

#         st.markdown("**Q: Spec filename style for Playwright?**")
#         st.markdown("""
# - We enforce **lower-camelCase**: `passwordReset.spec.js`, `contactForm.spec.js`, etc.
# - This is derived from your group name (`Folder`/`Feature`/`Requirements`), so name groups clearly.
# """)

#         st.markdown("**Q: How do I re-run just one test case?**")
#         st.markdown("""
# - Playwright: `npx playwright test e2e/tests/passwordReset.spec.js -g "TC4 - Request Password Reset with Unregistered Email"`
# - Cypress: `npx cypress run --spec "cypress/e2e/tests/passwordReset.spec.js"`
# """)

#         st.markdown("**Q: Can I change base URL per env?**")
#         st.markdown("""
# - Yes. Set `BASE_URL` env var:
#   - Playwright: `BASE_URL=https://staging.example.com npx playwright test`
#   - Cypress: `BASE_URL=https://staging.example.com npx cypress run`
# """)

#         st.markdown("**Still stuck?** Add a brief note in the UI and regenerate; the agent uses your hints to refine locators, flows, or structure.")

"""
Help tab for the GenAI QA Multi‑Agent Streamlit app.
This module is intentionally self‑contained and read‑only.
It explains:
  1) How to generate Manual Tests from Requirements (upload format + scenarios)
  2) How to generate Cypress/Playwright tests from Manual Tests
  3) After download: where to edit and what to change
  4) How to run locally (agents, UI, runners)
  5) FAQ & Troubleshooting

Add to streamlit_app.py as the fourth tab (see patch instructions in PR or README).
"""
import streamlit as st


def render_tab_help():
    st.title("Help & How-To • Test Generation")

    tabs = st.tabs([
        "1) Generate Manual Tests",
        "2) Generate Tests",
        "3) Generate Automation Project",
        "4) Manual Intervention Checklist",
        "5) Run Locally",
        "FAQ & Troubleshooting"
    ])

    # ---------------------- 1) Generate Manual Tests from Requirements ----------------------
    with tabs[0]:
        st.header("Generate Manual Tests")
        st.markdown("""
        ### What this does
        Convert **requirements** into a structured set of AIO **manual test cases**. Upload one or more files and the system merges them before generation.


        ### Supported formats (with samples)
        Upload multiple files (they’ll be merged before generation):
        - **CSV** – `requirements_template.csv`
        - **XLSX** – `requirements_template.xlsx`
        - **TXT** – plain text file
        - **DOCX** – Word file
        - **PDF** – text-based PDF
        - **XML** – `<Requirement>` structured document


        ### Recommended requirement structure
        Use one atomic requirement per row or block.
        - `Requirement ID` – unique identifier (e.g., REQ-LOGIN-001)
        - `Requirement Title` – short name
        - `Requirement Description` – acceptance criteria, constraints
        - Optional: `Feature/Module`, `Priority`, `Preconditions`, `NonFunctional`


        **Example CSV:**
        ```csv
        Requirement ID,Requirement Title,Requirement Description,Feature/Module,Priority
        REQ-LOGIN-001,User login with password,"Allow login with valid creds; lock after 5 failed attempts; remember-me option",Login,P0
        REQ-PWDRESET-001,Password reset via email,"Reset link is single-use; expires in 24h; show distinct success/error states",Auth,P1
        ```


        ### Input combinations (scenario coverage)
        You can select which combinations to expand:
        - ✅ Positive / Happy paths
        - ✅ Negative & Error states
        - ✅ Boundary / Empty inputs
        - ✅ Validation
        - ✅ Auth & Session
        - ✅ Security-sensitive flows
        - ⚙️ Performance sanity
        - ♿ Accessibility checks
        - 🔁 Concurrency (optional)


        ### How to generate
        1. Go to the **Requirements → Manual Tests** tab.
        2. Upload one or more files (any of the six formats).
        3. Select scenario coverage toggles.
        4. Set limits for min/default/max tests.
        5. Click **Generate** and review results.


        ### Limits
        - **Minimum tests:** 1
        - **Default generated tests:** 10
        - **Maximum tests per run:** 50 (configurable)
        - **Safety cap:** 1000


        ### Tips
        - Break compound requirements into smaller ones.
        - Include observable outcomes in descriptions.
        - Use consistent feature names for grouping.


        ### Outputs
        - Table of manual tests (each = one test)
        - Download as CSV or XLSX for automation.
        """)

    # ---------------------- 2) Generate Tests ----------------------
    with tabs[1]:
        st.header("Generate Tests (from manual cases)")
        st.markdown(
            """
This tool turns your **manual test cases** (Excel/CSV/JSON/Markdown text) into a runnable automation project.

**Inputs we accept**
- **Excel (.xlsx)** – preferred. Use a sheet named **`Test Cases`** (or we auto-detect close matches).
- **CSV** – with headers similar to the Excel format.
- **Raw text/JSON** – a JSON array of cases.

**Recommended Columns**
- `S.No` (number)  
- `Key` (e.g., TC1, TC2)  
- `Title`  
- `Steps` (multi-line)  
- `Expected Result`  
- `Data` (JSON/object or `k=v; k2=v2`)  
- `Folder` / `Feature` (for grouping)  
- `Requirements` (optional)
            """
        )

        with st.expander("📄 Example JSON row", expanded=False):
            st.code(
                """{
  "S.No": 5,
  "Key": "TC5",
  "Title": "Add Product to Cart",
  "Steps": "1. Login\n2. Go to Products\n3. Add item to cart\n4. Open cart",
  "Expected Result": "Item appears in cart",
  "Data": { "productId": "12345" },
  "Folder": "Cart",
  "Requirements": "R3"
}""",
                language="json",
            )

        st.subheader("How to start generation")
        st.markdown(
            """
**Option A: Upload**
1. Go to **Upload** in the app.
2. Select your `.xlsx` (or `.csv`) file.
3. (Optional) Add notes/hints (e.g., base URL, login path).
4. Click **Generate**.

**Option B: Paste JSON/Text**
1. Switch to **Text** mode.
2. Paste a JSON array or freeform description.
3. Click **Generate**.
            """
        )

    # ---------------------- 3) Generate Automation Project ----------------------
    with tabs[2]:
        st.header("Generate Automation Project (Cypress or Playwright)")
        st.markdown(
            """
Choose your framework in the UI: **Cypress** or **Playwright**.

The agent produces a complete project with:
- **Specs** grouped by `Folder` → `Feature` → `Requirements` → `default`
- **Page Objects (POM)**
- **Fixtures** (`testData.json`) containing **only** the `Data` field per test case
- **Traceability file** (`e2e/data/testcases.json`) with full normalized rows
- **Config** and **README** with run steps
            """
        )

        st.subheader("Naming conventions")
        st.markdown(
            """
**Playwright (JS, ESM)**
- Spec files: `e2e/tests/<groupInLowerCamel>.spec.js`
  - e.g. `passwordReset.spec.js`, `contactForm.spec.js`, `userAuthenticationAndCartFunctionality.spec.js`
- Page Objects: `e2e/pages/<PageName>.js` (e.g. `CartPage.js`) and always imported with the **`.js`** extension.
- JSON imports: `import testData from '../fixtures/testData.json' assert { type: 'json' }`.

**Cypress (JS, ESM)**
- Spec files: `cypress/e2e/tests/<group>.spec.js`
- Page Objects: `cypress/e2e/pages/<PageName>.js`
- Fixtures auto-written to `cypress/fixtures/testData.json`
            """
        )

        st.subheader("What the agent guarantees")
        st.markdown(
            """
- **One spec per group** with one test per row (no loops).
- Each test title is **`<Key> - <Title>`** (fallback to `TC<S.No>`).
- `testData.json` has **only** the `Data` payload per test case.
- Missing POMs referenced by specs are auto-created with safe skeletons (`// TODO: confirm locator`).
            """
        )

    # ---------------------- 4) Manual Intervention Checklist ----------------------
    with tabs[3]:
        st.header("Manual Intervention (before running)")
        st.markdown("These are the few places you **must** review/adjust:")

        st.markdown("#### 1. Base URL / Routes")
        st.code(
            """# Playwright: playwright.config.js
export default defineConfig({
  testDir: './e2e/tests',
  use: {
    baseURL: process.env.BASE_URL || 'http://localhost:3000'
  }
});
# Cypress: cypress.config.js
export default {
  e2e: {
    baseUrl: process.env.BASE_URL || 'http://localhost:3000',
  }
};""",
            language="javascript",
        )

        st.markdown("#### 2. Auth flows / sessions")
        st.markdown(
            """
- If your app needs login, ensure the **login path** is correct.
- Implement or update any `login` helper (Playwright fixture, Cypress command).
            """
        )

        st.markdown("#### 3. Locators marked TODO")
        st.markdown(
            """
- The agent prefers `getByRole`/`getByTestId`/`findByLabelText` etc.
- Any `// TODO: confirm locator` should be replaced with the real selector.
            """
        )

        st.markdown("#### 4. Test data & secrets")
        st.markdown(
            """
- Check `testData.json` for placeholder values.
- Do **not** hardcode secrets. Use env vars or a secret manager.
            """
        )

        st.markdown("#### 5. Flaky waits")
        st.markdown(
            """
- Replace brittle `wait`/`timeout` patterns with **explicit expectations** or **network/locator** waits.
            """
        )

        st.markdown("#### 6. Grouping & naming")
        st.markdown(
            """
- If grouping looks off, adjust `Folder`/`Feature`/`Requirements` in your source data and regenerate.
            """
        )

    # ---------------------- 5) Run Locally ----------------------
    with tabs[4]:
        st.header("Run Locally")

        col1, col2 = st.columns(2)
        with col1:
            st.subheader("▶️ Playwright")
            st.code(
                """# in the generated Playwright project
npm install
npx playwright install

# headless
npm test

# headed / debug
npx playwright test --headed
npx playwright test --debug

# run a single spec
npx playwright test e2e/tests/passwordReset.spec.js

# show the last report
npx playwright show-report""",
                language="bash",
            )

        with col2:
            st.subheader("▶️ Cypress")
            st.code(
                """# in the generated Cypress project
npm install

# interactive runner
npx cypress open

# headless
npm test

# run a single spec
npx cypress run --spec "cypress/e2e/tests/cart.spec.js" """,
                language="bash",
            )

        with st.expander("Where to find files"):
            st.markdown(
                """
- **Specs**  
  - Playwright: `e2e/tests/*.spec.js`  
  - Cypress: `cypress/e2e/tests/*.spec.js`  
- **Page Objects**  
  - Playwright: `e2e/pages/*.js`  
  - Cypress: `cypress/e2e/pages/*.js`  
- **Fixtures (Data only)**  
  - Playwright: `e2e/fixtures/testData.json`  
  - Cypress: `cypress/fixtures/testData.json`  
- **Traceability (full rows)**  
  - Playwright: `e2e/data/testcases.json`  
  - Cypress: `e2e/data/testcases.json`
                """
            )

    # ---------------------- FAQ & Troubleshooting ----------------------
    with tabs[5]:
        st.header("FAQ & Troubleshooting")

        st.markdown("**Q: Specs or POMs are missing (e.g., `CartPage.js`)?**")
        st.markdown(
            """
- Ensure your **group** contains a test case referencing Cart (Folder/Feature = `Cart`) so a spec is generated.
- The agent creates a POM for every page that a spec **imports**. If you manually add imports, a matching POM is output during generation.
- If you changed grouping after generation, **regenerate** so names and files line up.
            """
        )

        st.markdown("**Q: Fixture has metadata (Title/Steps) instead of only Data?**")
        st.markdown(
            """
- The agent enforces **Data-only** fixtures. If you edited files by hand, delete `testData.json` and **regenerate**.
            """
        )

        st.markdown("**Q: Spec filename style for Playwright?**")
        st.markdown(
            """
- We enforce **lower-camelCase**: `passwordReset.spec.js`, `contactForm.spec.js`, etc.
- This is derived from your group name (`Folder`/`Feature`/`Requirements`), so name groups clearly.
            """
        )

        st.markdown("**Q: How do I re-run just one test case?**")
        st.markdown(
            """
- Playwright: `npx playwright test e2e/tests/passwordReset.spec.js -g "TC4 - Request Password Reset with Unregistered Email"`
- Cypress: `npx cypress run --spec "cypress/e2e/tests/passwordReset.spec.js"`
            """
        )

        st.markdown("**Q: Can I change base URL per env?**")
        st.markdown(
            """
- Yes. Set `BASE_URL` env var:
  - Playwright: `BASE_URL=https://staging.example.com npx playwright test`
  - Cypress: `BASE_URL=https://staging.example.com npx cypress run`
            """
        )

        st.markdown(
            "**Still stuck?** Add a brief note in the UI and regenerate; "
            "the agent uses your hints to refine locators, flows, or structure."
        )
