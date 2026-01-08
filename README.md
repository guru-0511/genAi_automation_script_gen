# 🧠 GenAI QA Multi-Agent System  
**Automated Requirement-to-Test Conversion using Multi-Agent LLM Architecture**

---

## 📘 Overview

The **GenAI QA Multi-Agent System** automates the process of converting **requirements** into **manual test cases**, and then into **Playwright** or **Cypress** automated test scripts using a network of LLM-powered agents.

Each **agent** and **MCP server** runs as an independent **FastAPI microservice**, enabling modular scaling and independent testing.  
The **Streamlit UI** acts as a unified front-end interface for requirement input, execution monitoring, and output visualization.

---

## 🏗️ System Architecture

### Hierarchy:
```
Streamlit UI
   │
   ▼
 ┌──────────────────────────────────────────────────────────┐
 │                         INPUT                            │
 └──────────────────────────────────────────────────────────┘
   │
   ├──► Agent A1 → Req → Testcase Agent (Port 8001)
   ├──► Agent A2 → Testcase → Cypress Agent (Port 8002)
   ├──► Agent A3 → Testcase → Playwright Agent (Port 8003)
   │
   ├──► Testcase MCP Server (Port 8004)
   ├──► Cypress MCP Server (Port 8005)
   ├──► Playwright MCP Server (Port 8006)
   │
   └──► Shared MCP Core (OpenAI LLM backend)
         │
         ├── Result 1: Manual Testcases
         ├── Result 2: Cypress Code
         └── Result 3: Playwright Code
```

Each **agent** communicates with its respective **MCP server**, which connects to the shared **MCP Core** for LLM communication, prompt management, and output validation.

---

## ⚙️ Setup Instructions

### 1️⃣ Create and Activate Virtual Environment
```bash
python3 -m venv .venv
source .venv/bin/activate
```

### 2️⃣ Install Dependencies
```bash
pip install -r requirements.txt
```

### 3️⃣ Set Environment Variables
Create a `.env` file in the root directory:

```bash
OPENAI_API_KEY=sk-xxxxxx
OPENAI_MODEL=gpt-4o-mini
MCP_FORCE_FALLBACK=False
MCP_REFINEMENT_ENABLED=True
```

---

## 🚀 Running the System

### Run Agents
```bash
uvicorn agents.req2testcase_agent.main:app --port 8001 --reload
uvicorn agents.testcase2cypress_agent.main:app --port 8002 --reload
uvicorn agents.testcase2playwright_agent.main:app --port 8003 --reload
```

### Run MCP Servers
```bash
uvicorn testcase_mcp_server.main:app --port 8004 --reload
uvicorn cypress_mcp_server.main:app --port 8005 --reload
uvicorn playwright_mcp_server.main:app --port 8006 --reload
```

### Run Streamlit Frontend
```bash
streamlit run ./frontend/streamlit_app.py
```
Access it at: [http://localhost:8501](http://localhost:8501)

---

## 🧩 Folder Structure

```
genai-qa-multi-agent-system/
├── agents/
│   ├── req2testcase_agent/
│   ├── testcase2cypress_agent/
│   └── testcase2playwright_agent/
├── mcp_core/
├── testcase_mcp_server/
├── cypress_mcp_server/
├── playwright_mcp_server/
├── frontend/
│   └── streamlit_app.py
└── requirements.txt
```

---

## 🧠 Component Summary

| Component | Description | Port |
|------------|--------------|------|
| Req→Testcase Agent | Converts requirements into manual testcases. | 8001 |
| Testcase→Cypress Agent | Converts manual testcases into Cypress scripts. | 8002 |
| Testcase→Playwright Agent | Converts manual testcases into Playwright scripts. | 8003 |
| Testcase MCP Server | Handles testcase extraction and export. | 8004 |
| Cypress MCP Server | Generates Cypress code. | 8005 |
| Playwright MCP Server | Generates Playwright code. | 8006 |
| Streamlit Frontend | Dashboard for input and output visualization. | 8501 |

---

## 🧪 Demo Workflow

1. Open Streamlit UI.  
2. Upload requirement document (TXT, DOCX, or PDF).  
3. Req→Testcase Agent generates manual testcases.  
4. Cypress and Playwright agents generate automation scripts.  
5. Export CSV/XLSX or view code previews in the UI.

---

## ✅ Tips

- Run all services in **separate terminals**.  
- Keep `.env` secure — contains your OpenAI API key.  
- For production, use Docker or process managers (e.g., `pm2`, `supervisord`).  
- All agents must share the same MCP Core configuration.

---

## 🏁 Quick Recap

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

uvicorn agents.req2testcase_agent.main:app --port 8001 --reload
uvicorn agents.testcase2cypress_agent.main:app --port 8002 --reload
uvicorn agents.testcase2playwright_agent.main:app --port 8003 --reload
uvicorn testcase_mcp_server.main:app --port 8004 --reload
uvicorn cypress_mcp_server.main:app --port 8005 --reload
uvicorn playwright_mcp_server.main:app --port 8006 --reload
streamlit run ./frontend/streamlit_app.py
```
