import re
from typing import Dict, Any, List, Tuple
from mcp_core.llm_client import generate_json
import json
from collections import defaultdict

PLAYWRIGHT_PROMPT = """
You are a codegen agent that outputs a complete, runnable Playwright project in JavaScript (no TypeScript) using Page Object Model (POM).

INPUT:
- A JSON array of manual test cases (fields like Title, Steps, Expected Result, Data, Folder/Feature, Requirements, Priority, Tags, etc.)
- Optional user notes.

GOAL:
- Generate a runnable Playwright JS project using @playwright/test.

- Use **ES Modules only**:
  - Always use `import ...` syntax; **never** use `require(...)`.
  - When importing JSON, use: `import testData from '../fixtures/testData.json' assert { type: 'json' }`.
  - When importing page objects, include the `.js` extension (e.g., `import { LoginPage } from '../pages/LoginPage.js'`).

- Use POM:
  - `e2e/pages/*.js` for page objects
  - `e2e/tests/*.spec.js` for specs
  - `e2e/fixtures/testData.json` holding all testcase Data, **keyed by `Key`** (fallback to `TC<S.No>` if `Key` is missing)
  - `e2e/data/testcases.json` for input/fixtures (keep full rows: **S.No, Key, Title, Steps, Expected Result, Data, Requirements**, etc.)
  - `playwright.config.js`, `package.json`, `README.md`

- **Hooks in each spec (NO global setup file)**:
  - Every spec must declare inline hooks inside `test.describe('<group>')`.
  - Pattern (JavaScript, not TypeScript):
    ```js
    import { test, expect } from '@playwright/test';
    import { ContactFormPage } from '../pages/ContactFormPage.js';
    // Optional: import testData from '../fixtures/testData.json' assert { type: 'json' };

    test.describe('Contact Form', () => {
      let contactFormPage;

      test.beforeEach(async ({ page }) => {
        await page.goto('/contact');                // shared navigation for this group
        contactFormPage = new ContactFormPage(page); // instantiate POM once per test
      });

      test('TC7 - shows validation errors when required fields are empty', async ({ page }) => {
        await contactFormPage.submitContactForm('', '', '');
        await expect(page.getByRole('alert')).toBeVisible();         // prefer role-based locators
        await expect(page.getByText(/required/i)).toBeVisible();
      });

      test('TC8 - submits successfully with all required fields', async ({ page }) => {
        // const { Name, Email, Message } = testData['TC8'] || {};
        await contactFormPage.submitContactForm('Jane Doe', 'jane@doe.com', 'Hello!');
        await expect(page.getByRole('status')).toHaveText(/thank you/i);
      });
    });
    ```
  - Do **not** create any separate `setup.js` file. All shared per-group setup lives in the `beforeEach` hook inside that spec’s `describe`.

### 🔧 STRICT grouping, filenames, and POM guarantees (MANDATORY)

- **Spec grouping (one file per group):**
  - Group = `Folder` → else `Feature` → else `Requirements` → else `"default"`.
  - Create **exactly one** spec per distinct group. **Do not** merge multiple groups into a single spec.

- **Spec filenames (lower-camelCase):**
  - Path pattern: `e2e/tests/<camel>.spec.js`
  - `camel` = lower-camelCase of the group string.
    - “Password Reset” → `e2e/tests/passwordReset.spec.js`
    - “Contact Form” → `e2e/tests/contactForm.spec.js`
    - “User Authentication and Cart Functionality” → `e2e/tests/userAuthenticationAndCartFunctionality.spec.js`
  - Only use `default.spec.js` if **every** row fell into the `"default"` group.

- **POM import/output guarantees:**
  - For **every page referenced in a test**, you **must import** it with `.js`, e.g.:
    `import { CartPage } from '../pages/CartPage.js'`
  - For **every imported page**, you **must output** the matching file:
    - `e2e/pages/CartPage.js` exporting `class CartPage`
    - If locators are unknown, provide minimal methods and add `// TODO: confirm locator`.
  - **Do not** reference a page you didn’t import, and **do not** import a page you didn’t output.

### Tests & fixtures (STRICT)

- **Test structure rules:**
  - Generate **one explicit `test(...)` per test case row** in that group (no loops over datasets).
  - Each test title MUST be `<Key> - <Title>`; if `Key` is missing use `TC<S.No> - <Title>`.
  - In each test: `const t = testData['<Key>'] || testData['TC<S.No>'] || {};`
  - Map Steps → Playwright actions; map Expected Result → `expect(...)` from `@playwright/test`.
  - Prefer resilient locators: `getByRole`, `getByLabel`, `getByPlaceholder`, `getByTestId`.
  - If uncertain, add `// TODO: confirm locator` or `test.fixme("TODO: confirm locator")`.

- **Fixtures (`e2e/fixtures/testData.json`) rules:**
  - Must be a **single JSON object**: `{ "<Key or TC<S.No>>": <Data object>, ... }`.
  - **Only include the contents of the `Data` field** for each test case.
  - **Never include** metadata fields like `Title`, `Steps`, `Expected Result`, `Requirements`, etc.
  - If `Data` is empty/missing, store `{}` for that key.

- **Traceability data (`e2e/data/testcases.json`) rules:**
  - Must be a **single JSON array** of objects (no index-keyed object).
  - Each record has **exactly** these fields and casing:
    - `"S.No"` (number)
    - `"Key"` (string; if missing, synthesize `TC<S.No>`)
    - `"Title"` (string)
    - `"Steps"` (string; preserve newlines as `\\n`)
    - `"Expected Result"` (string)
    - `"Data"` (object; parse JSON strings to object; `{}` if empty)
    - `"Requirements"` (string; allow empty `""`)
  - Use UTF-8, pretty print with 2-space indentation, no trailing commas.

### Docs

- Add a minimal README with install/run steps.
- Include `playwright.config.js` (ESM) with a reasonable default config for `testDir: './e2e/tests'`.

### Deliverable (JSON ONLY)
{
  "files": [
    { "path": "package.json", "content": "..." },
    { "path": "playwright.config.js", "content": "..." },
    { "path": "e2e/pages/<Page>.js", "content": "..." },
    { "path": "e2e/fixtures/testData.json", "content": "..." },
    { "path": "e2e/data/testcases.json", "content": "..." },
    { "path": "e2e/tests/<feature>.spec.js", "content": "..." },
    { "path": "README.md", "content": "..." }
  ],
  "notes": []
}
Return valid JSON ONLY.
""".strip()


def _normalize_paths(files: list[dict]) -> list[dict]:
    out = []
    for f in files or []:
        p = (f.get("path") or "")
        c = f.get("content") or ""
        if isinstance(p, str):
            p = p.strip()
        out.append({"path": p, "content": c})
    return out

def _parse_data_field(v):
    if v in (None, ""): return {}
    if isinstance(v, (dict, list)): return v
    s = str(v).strip()
    if s[:1] in "{[":
        try: return json.loads(s)
        except Exception: return {"__raw": s}
    if "=" in s:  # "k=v;k2=v2"
        out = {}
        for chunk in s.split(";"):
            if "=" in chunk:
                k, val = chunk.split("=", 1)
                out[k.strip()] = val.strip()
        return out or {"__raw": s}
    return {"__raw": s}

def _build_fixture_map(rows: list[dict]) -> dict:
    def key_of(r: dict) -> str:
        k = (r.get("Key") or "").strip()
        if k: return k
        sno = r.get("S.No")
        return f"TC{int(sno)}" if str(sno).strip() else (r.get("Title") or "").strip() or "TC_"
    fixture = {}
    for r in rows or []:
        fixture[key_of(r)] = _parse_data_field(r.get("Data"))
    return fixture

def _ensure_fixtures(files: list[dict], rows: list[dict]) -> list[dict]:
    fixture = _build_fixture_map(rows)
    files_wo = [f for f in (files or []) if (f.get("path") or "").strip().lower() != "e2e/fixtures/testdata.json"]
    return files_wo + [{
        "path": "e2e/fixtures/testData.json",
        "content": json.dumps(fixture, ensure_ascii=False, indent=2)
    }]


def _normalize_int(n):
    try: return int(str(n).strip())
    except Exception: return None

def _project_rows_for_datafile(rows: list[dict]) -> list[dict]:
    out = []
    for r in rows or []:
        sno = _normalize_int(r.get("S.No"))
        key = (r.get("Key") or "").strip() or (f"TC{sno}" if sno is not None else "")
        steps = (r.get("Steps") or r.get("Test Steps") or "").replace("\r\n", "\n")
        exp   = (r.get("Expected Result") or r.get("Expected") or "").replace("\r\n", "\n")
        reqs  = (r.get("Requirements") or r.get("Requirement") or r.get("Req") or "") or ""
        out.append({
            "S.No": sno if sno is not None else "",
            "Key": key,
            "Title": (r.get("Title") or "").strip(),
            "Steps": steps,
            "Expected Result": exp,
            "Data": _parse_data_field(r.get("Data")),
            "Requirements": str(reqs),
        })
    return out

_IMPORT_PAGE = re.compile(
    r"""import\s+
        (?:
          \{\s*([A-Za-z0-9_]+)\s*\} |
          ([A-Za-z0-9_]+)
        )
        \s*from\s*['"]\.\./pages/([A-Za-z0-9_]+)\.js['"]
    """, re.VERBOSE,
)

def _pages_referenced_in_specs(files: list[dict]) -> set[str]:
    needed = set()
    for f in files or []:
        p = (f.get("path") or "").lower()
        if not p.endswith(".spec.js"): continue
        content = f.get("content") or ""
        for m in _IMPORT_PAGE.finditer(content):
            base = m.group(3)
            if base: needed.add(base)
    return needed

def _existing_pages(files: list[dict]) -> set[str]:
    pages = set()
    for f in files or []:
        m = re.match(r"e2e/pages/([A-Za-z0-9_]+)\.js$", f.get("path") or "")
        if m: pages.add(m.group(1))
    return pages

def _ensure_page_skeletons(files: list[dict]) -> list[dict]:
    have = _existing_pages(files)
    needed = _pages_referenced_in_specs(files)
    missing = sorted(needed - have)
    if not missing: return files
    add = []
    for page in missing:
        add.append({
            "path": f"e2e/pages/{page}.js",
            "content": (
                f"// Auto-generated skeleton for {page}\n"
                f"export class {page} {{\n"
                f"  async visit(page, path = '/') {{ await page.goto(path); }}\n"
                f"  // TODO: add methods with resilient locators (getByRole/getByLabel/...)\n"
                f"}}\n"
            )
        })
    return _merge_files(files, add)

DEFAULT_PW_VERSION = "1.49.0"

def _finalize_single_package_json_pw(files: list[dict], pw_ver: str = DEFAULT_PW_VERSION) -> list[dict]:
    others = [f for f in (files or []) if (f.get("path") or "").strip().lower() != "package.json"]
    pkg = {
        "name": "playwright-project",
        "private": True,
        "type": "module",
        "scripts": {"test": "playwright test"},
        "devDependencies": {"@playwright/test": pw_ver}
    }
    return others + [{"path": "package.json", "content": json.dumps(pkg, ensure_ascii=False, indent=2)}]


def _ensure_it_titles_with_keys(files: list[dict], rows: list[dict]) -> list[dict]:
    """
    Ensure each test title in .spec.js starts with Key or S.No.
    Works for Playwright's `test(...)` and `it(...)` (either style).
    """
    # map lower-cased Title -> identifier (Key or TC<S.No>)
    title_to_id = {}
    for r in rows or []:
        ident = (r.get("Key") or "").strip()
        if not ident and r.get("S.No") not in (None, ""):
            ident = f"TC{r['S.No']}"
        title = (r.get("Title") or "").strip()
        if title and ident:
            title_to_id[title.lower()] = ident

    new_files = []
    for f in files or []:
        path = f.get("path", "")
        if not path.lower().endswith(".spec.js"):
            new_files.append(f)
            continue

        content = f.get("content") or ""

        # Replace titles like test('Add Product to Cart', ...) → test('TC5 - Add Product to Cart', ...)
        for title, ident in title_to_id.items():
            # handle both single/double quotes; keep original casing of title in file
            pattern = re.compile(rf"(?P<fn>\b(test|it)\s*\()\s*(['\"])\s*({re.escape(title)})\s*\3", re.IGNORECASE)
            def _repl(m):
                quote = m.group(3)
                orig_title = m.group(4)
                return f"{m.group('fn')}{quote}{ident} - {orig_title}{quote}"
            content = pattern.sub(_repl, content)

        new_files.append({**f, "content": content})
    return new_files


def _group_rows(rows: List[dict]) -> List[Tuple[str, List[dict]]]:
    buckets = defaultdict(list)
    for r in rows or []:
        g = (r.get("Folder") or r.get("Feature") or r.get("Requirements") or "default").strip() or "default"
        buckets[g].append(r)
    MAX = 30
    grouped = []
    for key, items in buckets.items():
        for i in range(0, len(items), MAX):
            grouped.append((key if len(items) <= MAX else f"{key}#{i//MAX+1}", items[i:i+MAX]))
    return grouped


def _build_prompt_for_group(group_name: str, rows: List[dict], notes: str) -> str:
    ctx = [f"Feature/Folder group: {group_name}", "Test cases JSON:"]
    ctx.append(json.dumps(rows, ensure_ascii=False, indent=2))
    if notes.strip():
        ctx += ["User notes:", notes.strip()]
    return PLAYWRIGHT_PROMPT + "\n\n" + "\n".join(ctx)


def _merge_files(*file_lists: List[dict]) -> List[dict]:
    """
    Merge files by path. Latest wins. Ensure non-empty content.
    """
    merged: Dict[str, str] = {}
    for fl in file_lists:
        for f in (fl or []):
            path = f.get("path")
            content = f.get("content")
            if not path:
                continue
            if not isinstance(content, str) or not content.strip():
                # Skip empty content
                continue
            merged[path] = content
    return [{"path": p, "content": c} for p, c in merged.items()]

# ---------------------------------------------------------------------------
# 🧩 Ensure essential files exist even if LLM omits them
# ---------------------------------------------------------------------------
REQUIRED = ["package.json", "playwright.config.js", "README.md", "e2e/fixtures/testData.json"]

def _ensure_required(files: List[dict]) -> List[dict]:
    # normalize
    out = []
    for f in files or []:
        p = (f.get("path") or "").strip()
        out.append({"path": p, "content": f.get("content") or ""})

    def _find_idx(path_lc: str):
        for i, f in enumerate(out):
            if (f.get("path") or "").strip().lower() == path_lc:
                return i
        return None

    # package.json: upsert minimal; versions pinned later by _finalize_single_package_json_pw or _pin_playwright_version
    pkg_idx = _find_idx("package.json")
    if pkg_idx is None:
        out.append({
            "path": "package.json",
            "content": json.dumps({
                "name": "playwright-project",
                "private": True,
                "type": "module",
                "scripts": {"test": "playwright test"},
                "devDependencies": {"@playwright/test": "^1.49.0"}
            }, indent=2)
        })
    else:
        raw = out[pkg_idx]["content"] or "{}"
        try:
            pkg = json.loads(raw)
        except Exception:
            pkg = {}
        pkg.setdefault("name", "playwright-project")
        pkg.setdefault("private", True)
        pkg["type"] = "module"
        scripts = pkg.get("scripts") or {}
        scripts.setdefault("test", "playwright test")
        pkg["scripts"] = scripts
        pkg.setdefault("devDependencies", {})
        out[pkg_idx] = {"path": "package.json", "content": json.dumps(pkg, ensure_ascii=False, indent=2)}

    # playwright.config.js: ALWAYS overwrite with canonical
    cfg_content = (
        "import { defineConfig } from '@playwright/test';\n"
        "export default defineConfig({\n"
        "  testDir: './e2e/tests',\n"
        " timeout: 30000,\n"
        "  use: {\n" 
        "  headless: true,\n"
        "  viewport: { width: 1280, height: 720 },\n"
        "  actionTimeout: 0,\n"
        "},\n"   
        "});\n"
    )
    cfg_idx = _find_idx("playwright.config.js")
    if cfg_idx is None:
        out.append({"path": "playwright.config.js", "content": cfg_content})
    else:
        out[cfg_idx] = {"path": "playwright.config.js", "content": cfg_content}

    # README.md: ALWAYS overwrite with canonical
    readme = (
        "# Playwright Project\n\n"
        "## Installation\n\n"
        "```bash\n"
        "1. Clone the repository\n"
        "2. Run `npm install` to install dependencies.\n"
        "3. Run `npx playwright install` to install browsers.\n"
        "## Running Tests\n\n"
        "1. Run `npm test` to execute tests.\n"
        "2. Run `npx playwright show-report` to view the report.\n"
        "3. Run `npx playwright test --headed` to run tests in headed mode.\n"
        "4. Run `npx playwright test --debug` to run tests in debug mode.\n"
        "5. Run `npx playwright test --grep <test-name>` to run a specific test.\n"                       
        "```\n"
    )
    rd_idx = _find_idx("readme.md")
    if rd_idx is None:
        out.append({"path": "README.md", "content": readme})
    else:
        out[rd_idx] = {"path": "README.md", "content": readme}

    # fixtures/testData.json: add if missing
    if _find_idx("e2e/fixtures/testdata.json") is None:
        out.append({"path": "e2e/fixtures/testData.json", "content": "{}"})

    return out


def generate_project(sample_rows: List[dict], notes: str) -> Dict[str, Any]:
    """
    Batch across all rows; call LLM per group; merge files.
    """
    if not sample_rows:
        # still allow text-only flow
        payload = generate_json(_build_prompt_for_group("default", [], notes or ""),
                                temperature=0.15, max_output_tokens=12000)
        files = _merge_files(payload.get("files", []))
        
        # NEW: ensure scaffolds even for text-only
        files = _ensure_required(files)

        # NEW: create POM skeletons if specs exist
        files = _ensure_page_skeletons(files)

        # NEW: text-only → empty fixtures & data
        files = _ensure_fixtures(files, [])
        files = _merge_files(files, [{"path": "e2e/data/testcases.json", "content": "[]"}])

        files = _normalize_paths(files)
        # Either pin or finalize (pick one; finalize is bulletproof)
        # files = _pin_playwright_version(files, DEFAULT_PW_VERSION)
        files = _finalize_single_package_json_pw(files, DEFAULT_PW_VERSION)

        preview = ""
        for f in files:
            low = f["path"].lower()
            if low.endswith(".spec.js") or low.endswith("readme.md"):
                preview = f["content"]; break
        return {"files": files, "notes": payload.get("notes", []), "playwright_code": preview}

    # rows path (hybrid)
    groups = _group_rows(sample_rows)

    all_files: List[dict] = []
    all_notes: List[str] = []
    for (gname, rows) in groups:
        prompt = _build_prompt_for_group(gname, rows, notes or "")
        payload = generate_json(prompt, temperature=0.15, max_output_tokens=12000)  # clamp to model limit
        all_files = _merge_files(all_files, payload.get("files", []))
        all_notes.extend(payload.get("notes", []))

    # NEW: ensure required scaffolds
    all_files = _ensure_required(all_files)

    # NEW: add missing page objects for any spec that exists
    all_files = _ensure_page_skeletons(all_files)

    # NEW: fixtures built from Data column
    all_files = _ensure_fixtures(all_files, sample_rows)

    all_files = _merge_files(
        all_files,
        [{"path": "e2e/data/testcases.json",
        "content": json.dumps(_project_rows_for_datafile(sample_rows), ensure_ascii=False, indent=2)}]
    )

    # NEW: enforce test titles: '<Key|TC#> - <Title>'
    all_files = _ensure_it_titles_with_keys(all_files, sample_rows)

    all_files = _normalize_paths(all_files)
    # Either pin or finalize (finalize wins vs stubborn model output)
    # all_files = _pin_playwright_version(all_files, DEFAULT_PW_VERSION)
    all_files = _finalize_single_package_json_pw(all_files, DEFAULT_PW_VERSION)

    # pick a preview for UI
    preview = ""
    for f in all_files:
        low = f["path"].lower()
        if low.endswith(".spec.js") or low.endswith("readme.md"):
            preview = f["content"]; break

    return {"files": all_files, "notes": all_notes, "playwright_code": preview}

