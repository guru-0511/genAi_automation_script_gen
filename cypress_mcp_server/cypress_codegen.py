# cypress_mcp_server/codegen.py
import re
from typing import Dict, Any, List, Tuple
from mcp_core.llm_client import generate_json
import json
from collections import defaultdict

CYPRESS_PROMPT = """
You are a codegen agent that outputs a complete, runnable **Cypress** project in JavaScript (no TypeScript) using a Page Object Model (POM) style.

INPUT:
- A JSON array of manual test cases (fields like Title, Steps, Expected Result, Data, Folder/Feature, Requirements, Priority, Tags, etc.)
- Optional user notes.

GOAL:
- Generate a runnable Cypress JS project (ESM). Project layout:
  - `cypress/e2e/tests/*.spec.js` for specs (one spec per Feature/Folder or Requirement group)
  - `cypress/e2e/pages/*.js` for page objects — ensure a page object file exists for every page/feature referenced by the specs (e.g., LoginPage, PasswordResetPage, CartPage, ContactFormPage)
  - `cypress/support/commands.js` for custom commands (include @testing-library/cypress add-commands)
  - `cypress/fixtures/testData.json` holding all testcase `Data`, keyed by testcase Key or Title (pick Key if present, else Title)
  - `e2e/data/testcases.json` containing the full rows as provided (for traceability)
  - `cypress.config.js`, `package.json`, `README.md`
- Fixtures rules (**MANDATORY**):
  - `e2e/fixtures/testData.json` must be a single JSON object: `{ "<Key or TC<S.No>>": <Data object>, ... }`.
  - **Only include the contents of the `Data` field** for each testcase.
  - **Never include** metadata fields in the fixture: `Title`, `Steps`, `Expected Result`, `Requirements`, `Priority`, `Tags`, etc.
  - If `Key` exists, use it as the fixture key (e.g., `"TC1"`). Otherwise use `TC<S.No>`.
  - If `Data` is empty/missing, store `{}` for that key.
  - Example (expected):
    {
      "TC1": { "username": "testuser", "password": "securePassword123" },
      "TC2": { "email": "user@example.com" }
    }

- Data file rules for `e2e/data/testcases.json` (**MANDATORY**):
  - Write a **single JSON array** of objects (records). **Do not** use an index-keyed object.
  - Each record **must** include exactly these fields (with these exact keys and casing):
    - `"S.No"` (number)
    - `"Key"` (string; if missing, synthesize `TC<S.No>`)
    - `"Title"` (string)
    - `"Steps"` (string; preserve newlines as `\n` within the JSON string)
    - `"Expected Result"` (string)
    - `"Data"` (object; if the source is a JSON string, parse it to an object; if empty, `{}`)
    - `"Requirements"` (string; allow empty `""` if absent)
  - Preserve all non-empty values. If a column is missing in the input, create the field with a sensible default as above.
  - Use UTF-8, pretty print with 2-space indentation, no trailing commas.

  - **Example (expected structure):**
    [
      {
        "S.No": 1,
        "Key": "TC1",
        "Title": "Successful User Login",
        "Steps": "1. Navigate to the login page.\\n2. Enter a valid username in the username field.\\n3. Enter a valid password in the password field.\\n4. Check the 'Remember Me' option.\\n5. Click the 'Login' button.",
        "Expected Result": "User is successfully logged in and redirected to the dashboard.",
        "Data": { "username": "testuser", "password": "securePassword123" },
        "Requirements": "R1"
      }
    ]

- Map Steps → Cypress actions; Expected Result → `should(...)` or `expect(...)` assertions.
- Prefer resilient locators (data-* and role/label helpers when available). If uncertain, add `// TODO: confirm locator` above the line.
- Parameterize with Data/Datasets when available:
  - In specs, **load fixtures** with `cy.fixture('testData.json').then((data) => { const t = data[<key>]; ... })`
  - Do NOT hardcode large inline objects in specs when a Data payload exists — read from fixtures instead.
  - Use standard Cypress APIs (`cy.visit`, `cy.get`, `cy.contains`, `cy.findByRole`, `cy.findByLabelText`, etc.). If you use Testing Library matchers, include the `@testing-library/cypress` setup in `commands.js` and project devDeps.
- Each `it()` title **must start with the Test Case identifier**:
  - If `Key` field exists, use: `it('<Key> - <Title>', ...)`
  - Else, if `S.No` exists, use: `it('TC<No> - <Title>', ...)`
  - This helps link automated tests back to their manual test cases.
- Add a minimal README with run steps.
- Include at least one simple POM example (a page class in `cypress/e2e/pages/*.js`) referenced by tests.

DELIVERABLE (JSON ONLY):
{
 "files": [
   { "path": "package.json", "content": "..." },
   { "path": "cypress.config.js", "content": "..." },
   { "path": "cypress/support/commands.js", "content": "..." },
   { "path": "cypress/e2e/pages/<Page>.js", "content": "..." },
   { "path": "cypress/fixtures/testData.json", "content": "..." },
   { "path": "e2e/data/testcases.json", "content": "..." },
   { "path": "cypress/e2e/tests/<feature>.spec.js", "content": "..." },
   { "path": "README.md", "content": "..." }
 ],
 "notes": []
}
Return valid JSON ONLY.
""".strip()


def _safe_json(obj) -> str:
    try:
        return json.dumps(obj, ensure_ascii=False, indent=2)
    except Exception:
        return "[]"
    

def _existing_pages(files: list[dict]) -> set[str]:
    """Return existing page basenames without extension (e.g., 'LoginPage')."""
    pages = set()
    for f in files or []:
        p = f.get("path") or ""
        m = re.match(r"cypress/e2e/pages/([A-Za-z0-9_]+)\.js$", p)
        if m:
            pages.add(m.group(1))
    return pages

# Matches:
#   import { PasswordResetPage } from '../pages/PasswordResetPage.js'
#   import PasswordResetPage from '../pages/PasswordResetPage.js'
_IMPORT_PAGE = re.compile(
    r"""import\s+             # import
        (?:
          \{\s*([A-Za-z0-9_]+)\s*\}   # named import → group(1)
          |([A-Za-z0-9_]+)            # default import → group(2)
        )
        \s*from\s*['"]\.\./pages/([A-Za-z0-9_]+)\.js['"]   # path basename → group(3)
    """,
    re.VERBOSE,
)

def _pages_referenced_in_specs(files: list[dict]) -> set[str]:
    """Scan spec content for imports from ../pages/*.js. Return basenames like 'PasswordResetPage'."""
    needed = set()
    for f in files or []:
        path = (f.get("path") or "").lower()
        if not path.endswith(".spec.js"):
            continue
        content = f.get("content") or ""
        for m in _IMPORT_PAGE.finditer(content):
            # Prefer the file basename (group 3). It’s the source of truth for the page filename.
            base = m.group(3)
            if base:
                needed.add(base)
    return needed

def _ensure_page_skeletons(files: list[dict]) -> list[dict]:
    """Create POM skeletons only for pages actually imported by specs."""
    have = _existing_pages(files)
    needed = _pages_referenced_in_specs(files)
    missing = sorted(needed - have)
    if not missing:
        return files

    skeletons = []
    for page in missing:
        skeletons.append({
            "path": f"cypress/e2e/pages/{page}.js",
            "content": (
                f"// Auto-generated skeleton for {page}\n"
                f"export class {page} {{\n"
                f"  visit(path = '/') {{ cy.visit(path); }}\n"
                f"  // TODO: add methods with resilient locators\n"
                f"}}\n"
            )
        })
    return _merge_files(files, skeletons)

def _build_fixture_map(rows: list[dict]) -> dict:
    """
    Build {keyOrTitle: Data} map from sample_rows.
    - prefer 'Key' if present else 'Title' as the key.
    - parse/normalize Data to dict/list if string.
    """
    def key_of(r: dict) -> str:
        k = (r.get("Key") or "").strip()
        if k:
            return k
        t = (r.get("Title") or "").strip()
        return t or f"TC_{r.get('S.No', '')}"

    def parse_data(v):
        if v in (None, ""):
            return {}
        if isinstance(v, (dict, list)):
            return v
        s = str(v).strip()
        if s.startswith("{") or s.startswith("["):
            try: return json.loads(s)
            except Exception: return {"__raw": s}
        # k=v; k2=v2
        if "=" in s:
            out = {}
            for chunk in s.split(";"):
                if "=" in chunk:
                    k, val = chunk.split("=", 1)
                    out[k.strip()] = val.strip()
            return out or {"__raw": s}
        return {"__raw": s}

    fixture = {}
    for r in rows or []:
        key = key_of(r)
        fixture[key] = parse_data(r.get("Data"))
    return fixture

def _normalize_int(n):
    try:
        return int(str(n).strip())
    except Exception:
        return None

def _parse_data_field(v):
    if v in (None, ""): return {}
    if isinstance(v, (dict, list)): return v
    s = str(v).strip()
    if s[:1] in "{[":
        try: return json.loads(s)
        except Exception: return {"__raw": s}
    if "=" in s:  # k=v;k2=v2
        out = {}
        for chunk in s.split(";"):
            if "=" in chunk:
                k, val = chunk.split("=", 1)
                out[k.strip()] = val.strip()
        return out or {"__raw": s}
    return {"__raw": s}

def _project_rows_for_datafile(rows: list[dict]) -> list[dict]:
    """Return only the required fields with exact casing and parsed Data."""
    out = []
    for r in rows or []:
        sno = _normalize_int(r.get("S.No"))
        key = (r.get("Key") or "").strip()
        if not key:
            key = f"TC{sno}" if sno is not None else ""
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


def _ensure_fixtures(files: list[dict], rows: list[dict]) -> list[dict]:
    """Always (re)write cypress/fixtures/testData.json from rows' Data fields."""
    fixture = _build_fixture_map(rows)   # includes ALL rows; {} when Data is empty
    # hard-replace by removing any prior file and appending the new one
    files_wo_fixture = [f for f in (files or [])
                        if (f.get("path") or "").strip().lower() != "cypress/fixtures/testdata.json"]
    return files_wo_fixture + [{
        "path": "cypress/fixtures/testData.json",
        "content": _safe_json(fixture)
    }]


def _ensure_it_titles_with_keys(files: list[dict], rows: list[dict]) -> list[dict]:
    """
    Ensure each `it()` title in .spec.js files includes test case Key or S.No prefix.
    """
    key_map = {}
    for r in rows or []:
        key = r.get("Key") or f"TC{r.get('S.No', '')}"
        title = (r.get("Title") or "").strip()
        if title and key:
            key_map[title.lower()] = key

    new_files = []
    for f in files or []:
        path = f.get("path", "")
        if not path.lower().endswith(".spec.js"):
            new_files.append(f)
            continue

        content = f.get("content") or ""
        for title, key in key_map.items():
            pattern = re.compile(rf"it\(['\"]\s*{re.escape(title)}\s*['\"]", re.IGNORECASE)
            content = pattern.sub(f"it('{key} - {title}'", content)
        new_files.append({**f, "content": content})
    return new_files

def _group_rows(rows: List[dict]) -> List[Tuple[str, List[dict]]]:
    """
    Group testcases so each LLM call is manageable.
    Prefer Folder, fall back to Requirements, else 'default'.
    """
    buckets = defaultdict(list)
    for r in rows or []:
        key = (r.get("Folder") or r.get("Requirements") or "default").strip() or "default"
        buckets[key].append(r)

    MAX_ROWS_PER_GROUP = 30
    grouped = []
    for key, items in buckets.items():
        for i in range(0, len(items), MAX_ROWS_PER_GROUP):
            grouped.append((
                f"{key}#{i//MAX_ROWS_PER_GROUP+1}" if len(items) > MAX_ROWS_PER_GROUP else key,
                items[i:i+MAX_ROWS_PER_GROUP]
            ))
    return grouped


def _build_prompt_for_group(group_name: str, rows: List[dict], notes: str) -> str:
    ctx = [f"Feature/Folder group: {group_name}", "Test cases JSON:"]
    ctx.append(json.dumps(rows, ensure_ascii=False, indent=2))
    if notes.strip():
        ctx += ["User notes:", notes.strip()]
    return CYPRESS_PROMPT + "\n\n" + "\n".join(ctx)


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
                continue
            merged[path] = content
    return [{"path": p, "content": c} for p, c in merged.items()]


DEFAULT_CYPRESS_VERSION = "13.13.0"
DEFAULT_CYPRESS_TL_VERSION = "10.0.0"

def _finalize_single_package_json(files: list[dict],
                                  cypress_version: str = DEFAULT_CYPRESS_VERSION,
                                  tl_version: str = DEFAULT_CYPRESS_TL_VERSION) -> list[dict]:
    """
    Last-resort, last-step hammer:
    - Remove *every* existing package.json (any casing / stray spaces).
    - Append exactly one canonical package.json with pinned deps and ESM.
    """
    others = [
        f for f in (files or [])
        if (f.get("path") or "").strip().lower() != "package.json"
    ]

    pkg = {
        "name": "cypress-project",
        "private": True,
        "version": "1.0.0",
        "type": "module",
        "scripts": {
            "test": "cypress run",
            "cy:open": "cypress open"
        },
        "devDependencies": {
            "cypress": cypress_version,
            "@testing-library/cypress": tl_version
        }
    }

    final_pkg = {
        "path": "package.json",
        "content": json.dumps(pkg, ensure_ascii=False, indent=2)
    }

    return others + [final_pkg]

def _normalize_paths(files: list[dict]) -> list[dict]:
    # ensure no trailing spaces or case differences cause duplicate keys later
    out = []
    for f in files or []:
        p = (f.get("path") or "")
        c = f.get("content") or ""
        if isinstance(p, str):
            p = p.strip()
        out.append({"path": p, "content": c})
    return out



# ---------------------------------------------------------------------------
# 🧩 Ensure essential files exist even if the LLM omits them
# ---------------------------------------------------------------------------
REQUIRED = ["package.json", 
            "cypress.config.js", 
            "README.md", 
            "cypress/support/commands.js",
            "cypress/fixtures/testData.json"]

def _ensure_required(files: List[dict]) -> List[dict]:
    """
    Normalize/replace required files even if the LLM already created them.
    - package.json: enforce ESM + scripts; don't leave LLM's old versions.
    - cypress.config.js: write canonical ESM config.
    - support/commands.js, README.md, fixtures: add if missing.
    """
    # normalize path whitespace for all files
    norm = []
    for f in files or []:
        p = (f.get("path") or "")
        c = f.get("content") or ""
        if isinstance(p, str):
            p = p.strip()
        norm.append({"path": p, "content": c})
    out = norm[:]

    def _find_idx(path_lc: str):
        for i, f in enumerate(out):
            if (f.get("path") or "").strip().lower() == path_lc:
                return i
        return None

    # --- package.json: upsert + normalize ESM + scripts; leave versions to _pin_cypress_version ---
    pkg_idx = _find_idx("package.json")
    if pkg_idx is None:
        out.append({
            "path": "package.json",
            "content": json.dumps({
                "name": "cypress-project",
                "private": True,
                "version": "1.0.0",
                "type": "module",
                "scripts": {
                    "test": "cypress run",
                    "cy:open": "cypress open"
                },
                "devDependencies": {
                    # temporary; exact versions will be pinned later by _pin_cypress_version
                    "cypress": "^13.13.0",
                    "@testing-library/cypress": "^10.0.0"
                }
            }, indent=2)
        })
    else:
        raw = out[pkg_idx].get("content") or "{}"
        try:
            pkg = json.loads(raw)
        except Exception:
            pkg = {}
        pkg.setdefault("name", "cypress-project")
        pkg.setdefault("private", True)
        pkg.setdefault("version", "1.0.0")
        pkg["type"] = "module"
        scripts = pkg.get("scripts") or {}
        scripts.setdefault("test", "cypress run")
        scripts.setdefault("cy:open", "cypress open")
        pkg["scripts"] = scripts
        # don't pin here; let _pin_cypress_version set exact versions
        if "devDependencies" not in pkg:
            pkg["devDependencies"] = {}
        out[pkg_idx] = {"path": "package.json", "content": json.dumps(pkg, ensure_ascii=False, indent=2)}

    # --- cypress.config.js: upsert canonical ESM config ---
    cfg_idx = _find_idx("cypress.config.js")
    cfg_content = (
        "export default {\n"
        "  e2e: {\n"
        "    baseUrl: process.env.BASE_URL || 'http://localhost:3000',\n"
        "    specPattern: 'cypress/e2e/tests/**/*.spec.js',\n"
        "    supportFile: 'cypress/support/commands.js'\n"
        "  }\n"
        "};\n"
    )
    if cfg_idx is None:
        out.append({"path": "cypress.config.js", "content": cfg_content})
    else:
        out[cfg_idx] = {"path": "cypress.config.js", "content": cfg_content}

    # --- support/commands.js: add if missing ---
    if _find_idx("cypress/support/commands.js") is None:
        out.append({
            "path": "cypress/support/commands.js",
            "content": (
                "// Custom Cypress commands & Testing Library setup\n"
                "import '@testing-library/cypress/add-commands';\n"
                "// e.g., Cypress.Commands.add('login', (u,p)=>{ /* ... */ })\n"
            )
        })

    # --- README.md: always overwrite with canonical README ---
    readme_content = (
        "# Cypress Project (POM)\n\n"
        "## Setup\n\n"
        "```bash\n"
        "npm install\n"
        "npx cypress open   # interactive\n"
        "npm test           # headless\n"
        "```\n\n"
        "## Project layout\n"
        "- cypress/e2e/pages/*.js\n"
        "- cypress/e2e/tests/*.spec.js\n"
        "- cypress/support/commands.js\n"
        "- cypress/fixtures/testData.json  # Data only, keyed by TC id\n"
        "- e2e/data/testcases.json         # Full rows (Title, Steps, Expected Result, Data, Requirements)\n"
    )
    rd_idx = _find_idx("readme.md")
    if rd_idx is None:
        out.append({"path": "README.md", "content": readme_content})
    else:
        out[rd_idx] = {"path": "README.md", "content": readme_content}

    # --- fixtures/testData.json: add if missing ---
    if _find_idx("cypress/fixtures/testdata.json") is None:
        out.append({"path": "cypress/fixtures/testData.json", "content": "{}"})

    return out


# -----------------------
# Entry point
# -----------------------
def generate_project(sample_rows: List[dict], notes: str) -> Dict[str, Any]:
    """
    Batch across all rows; call LLM per group; merge files.
    Mirrors your Playwright codegen flow for output structure and preview.
    """
    print("🚀 generate_project() STARTED for Cypress")

    if not sample_rows:
        payload = generate_json(
            _build_prompt_for_group("default", [], notes or ""),
            temperature=0.15,
            max_output_tokens=12000
        )
        files = _merge_files(payload.get("files", []))
        
        # Ensure essentials (support, fixtures, etc.)
        files = _ensure_required(files)
        files = _ensure_page_skeletons(files)
        # Text-only → empty fixtures/data
        files = _ensure_fixtures(files, [])
        files = _merge_files(files, [
            {"path": "e2e/data/testcases.json", "content": "[]"}
        ])

        # normalize paths one last time
        files = _normalize_paths(files)

        # 🔨 FINAL hammer: replace every package.json with one canonical, pinned file
        files = _finalize_single_package_json(files)

        preview = ""
        for f in files:
            low = f["path"].lower()
            if low.endswith(".spec.js") or low.endswith("readme.md"):
                preview = f["content"]; break

        return {"files": files, "notes": payload.get("notes", []), "cypress_code": preview}

    # --- rows path ---
    groups = _group_rows(sample_rows)

    all_files: List[dict] = []
    all_notes: List[str] = []
    for (gname, rows) in groups:
        prompt = _build_prompt_for_group(gname, rows, notes or "")
        payload = generate_json(prompt, temperature=0.15, max_output_tokens=12000)
        all_files = _merge_files(all_files, payload.get("files", []))
        all_notes.extend(payload.get("notes", []))

    # Ensure essentials
    all_files = _ensure_required(all_files)

     # 🚧 If model forgot a POM for a generated spec, create skeletons
    all_files = _ensure_page_skeletons(all_files)

    # 🧩 Always add fixtures from Data column
    all_files = _ensure_fixtures(all_files, sample_rows)

    all_files = _merge_files(
        all_files,
        [{"path": "e2e/data/testcases.json",
        "content": json.dumps(_project_rows_for_datafile(sample_rows), ensure_ascii=False, indent=2)}]
)

    all_files = _ensure_it_titles_with_keys(all_files, sample_rows)

    # normalize paths one last time
    all_files = _normalize_paths(all_files)

    # 🔨 FINAL hammer: replace every package.json with one canonical, pinned file
    all_files = _finalize_single_package_json(all_files)

    # pick a preview for UI
    preview = ""
    for f in all_files:
        low = f["path"].lower()
        if low.endswith(".spec.js") or low.endswith("readme.md"):
            preview = f["content"]; break
        

    return {"files": all_files, "notes": all_notes, "cypress_code": preview}
