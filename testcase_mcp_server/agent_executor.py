import os
from typing import Optional
from openai import OpenAI
from mcp_core.config import settings

def _fallback_template(prompt: str) -> str:
    # lines = [ln.strip() for ln in prompt.splitlines() if ln.strip()]
    # return " ".join(lines)[:3000]
    # very basic: echo trimmed prompt, LLM-like outline stub provided by service
    return prompt[:6000]

_client: Optional[OpenAI] = None

def _get_client() -> Optional[OpenAI]:
    """
    Returns a cached OpenAI client if available. Respects:
      - settings.FORCE_FALLBACK
      - settings.REFINEMENT_ENABLED
      - settings.OPENAI_API_KEY (preferred)
      - env OPENAI_API_KEY / MCP_OPENAI_API_KEY (fallback)
    """
    global _client

    # Config switches can disable LLM entirely
    if settings.FORCE_FALLBACK or not settings.REFINEMENT_ENABLED:
        print("[MCP] LLM disabled by config: "
              f"FORCE_FALLBACK={settings.FORCE_FALLBACK}, "
              f"REFINEMENT_ENABLED={settings.REFINEMENT_ENABLED}")
        return None
    
    if _client is not None:
       return _client
    
    api_key = (settings.OPENAI_API_KEY or "").strip()
    
    if not api_key:
        print("[MCP] No API key visible to process; using fallback.")
        return None
    
    # print("open API Key:", {api_key}) 

    try:
        _client = OpenAI(api_key=api_key)
        print(f"[MCP] OpenAI client initialized (model={settings.OPENAI_MODEL}).")
        return _client
    except Exception as e:
        print(f"[MCP] Failed to initialize OpenAI client: {e}")
        return None

def generate_with_llm(prompt: str, system: Optional[str] = None, temperature: float = 0.0) -> str:
    """
    Centralized LLM call used by services/req2testcase_service.py.
    Falls back deterministically when no key or on errors.
    """
    client = _get_client()
    print("client:", {client})
    if client is None:
        print("[MCP] No OpenAI client; using deterministic fallback.")
        return _fallback_template(prompt)

    try:
        #  print(f"[MCP → OpenAI] Prompt preview: {prompt[:200]}{'...' if len(prompt)>200 else ''}")
        prompt_preview = prompt[:160].replace('\n', ' ')
        ellipsis = '...' if len(prompt) > 160 else ''
        print(f"[MCP → OpenAI] {settings.OPENAI_MODEL}: {prompt_preview}{ellipsis}")

        resp = client.responses.create(
            model=settings.OPENAI_MODEL,            # e.g., "gpt-4o" or "gpt-4o-mini"
            instructions=system or settings.DEFAULT_SYSTEM_PROMPT,
            input=prompt,
            temperature=temperature,
        )
        text = (resp.output_text or "").strip()
        # print(f"[OpenAI → MCP] Text preview: {text[:200]}{'...' if len(text)>200 else ''}")
        text_ellipsis = '...' if len(text) > 160 else ''
        print(f"[OpenAI → MCP] preview: {text[:160]}{text_ellipsis}")
        return text or _fallback_template(prompt)
    except Exception as e:
        print(f"[MCP/OpenAI Error] {e}")
        return _fallback_template(prompt)


