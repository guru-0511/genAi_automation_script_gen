import streamlit as st
import os, sys
# ensure this script's folder is on sys.path so "tabs", "components", "utils" are importable
# sys.path.append(os.path.dirname(__file__))

FILE_DIR = os.path.dirname(os.path.abspath(__file__))      # .../<repo>/frontend
PROJECT_ROOT = os.path.dirname(FILE_DIR)                    # .../<repo>
for p in (PROJECT_ROOT, FILE_DIR):
    if p not in sys.path:
        sys.path.insert(0, p)

from tabs.tab_requirements import render_tab_requirements
from tabs.tab_cypress import render_tab_cypress
from tabs.tab_playwright import render_tab_playwright
from tabs.tab_help import render_tab_help

st.set_page_config(page_title="GenAI QA Multi-Agent System", layout="wide")

st.markdown("""
<style>
.img-card {display:inline-block; padding:10px 12px; border-radius:16px;
  background: white; box-shadow: 0 6px 24px rgba(0,0,0,.08); }
.img-card img { border-radius:12px; max-width:100%; height:auto; display:block; }
</style>
""", unsafe_allow_html=True)

st.title("🧪 GenAI QA Multi-Agent System")

tabs = st.tabs([
    "📝 Requirements → Manual Tests",
    "⚡ Manual Tests → Cypress",
    "🎭 Manual Tests → Playwright",
    "❓ Help",
])

with tabs[0]:
    render_tab_requirements()

with tabs[1]:
    render_tab_cypress()

with tabs[2]:
    render_tab_playwright()

with tabs[3]:
    render_tab_help()
