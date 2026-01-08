from __future__ import annotations
import os
import json
import time
import random
from typing import Optional, Dict, Any, List
from openai import OpenAI
from mcp_core.config import settings

# -------------------------------------------------------------------
# 🔧 Lightweight logging setup
# -------------------------------------------------------------------
import logging

logger = logging.getLogger("mcp_core.llm_client")
if not logger.handlers:
    handler = logging.StreamHandler()
    formatter = logging.Formatter(
        "%(asctime)s | %(levelname)s | %(name)s | %(message)s"
    )
    handler.setFormatter(formatter)
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)

# --------------  Configuration & Globals -----------------
_client: Optional[OpenAI] = None

# -------------------------------------------------------------------
# Utility: fallback template (used when LLM is disabled or unavailable)
# -------------------------------------------------------------------
def _fallback_template(prompt: str) -> str:
    """Return a deterministic truncated fallback output."""
    return (prompt or "")[:6000]


# -------------------------------------------------------------------
# Cached OpenAI client initialization
# -------------------------------------------------------------------
def _get_client() -> Optional[OpenAI]:
    """
    Returns a cached OpenAI client if available. Respects:
      - settings.FORCE_FALLBACK
      - settings.REFINEMENT_ENABLED
      - settings.OPENAI_API_KEY
      - environment variables
    """
    global _client

    if settings.FORCE_FALLBACK or not settings.REFINEMENT_ENABLED:
        logger.info(
            "[MCP] LLM disabled by config: "
            f"FORCE_FALLBACK={settings.FORCE_FALLBACK}, "
            f"REFINEMENT_ENABLED={settings.REFINEMENT_ENABLED}"
        )
        return None

    if _client is not None:
        return _client

    api_key = (settings.OPENAI_API_KEY or os.getenv("OPENAI_API_KEY") or "").strip()
    if not api_key:
        logger.warning("[MCP] No OpenAI API key visible; using fallback mode.")
        return None

    kwargs = {"api_key": api_key}
    if getattr(settings, "OPENAI_BASE_URL", None):
        kwargs["base_url"] = settings.OPENAI_BASE_URL
    if getattr(settings, "OPENAI_ORG", None):
        kwargs["organization"] = settings.OPENAI_ORG
    if getattr(settings, "OPENAI_TIMEOUT_SECS", None):
        kwargs["timeout"] = int(settings.OPENAI_TIMEOUT_SECS)

    try:
        _client = OpenAI(**kwargs)
        logger.info(f"[MCP] OpenAI client initialized (model={settings.OPENAI_MODEL}).")
        return _client
    except Exception as e:
        logger.error(f"[MCP] Failed to initialize OpenAI client: {e}")
        return None


# -------------------------------------------------------------------
# Simple free-form generation (string output)
# -------------------------------------------------------------------
def generate_text(prompt: str, system: Optional[str] = None, temperature: float = 0.0) -> str:
    """Return plain text from the LLM (no strict JSON)."""
    client = _get_client()
    if client is None:
        logger.info("[MCP] No OpenAI client; returning fallback.")
        return _fallback_template(prompt)

    preview = (prompt or "").replace("\n", " ")
    if len(preview) > 160:
        preview = preview[:160] + "..."
    logger.info(f"[MCP → OpenAI] {settings.OPENAI_MODEL}: {preview}")

    try:
        resp = client.responses.create(
            model=settings.OPENAI_MODEL,
            instructions=system or getattr(settings, "DEFAULT_SYSTEM_PROMPT", None),
            input=prompt,
            temperature=temperature,
        )
        text = (resp.output_text or "").strip()
        if text:
            logger.info(f"[OpenAI → MCP] preview: {text[:160]}{'...' if len(text) > 160 else ''}")
        else:
            logger.warning("[MCP] Empty LLM response; using fallback.")
        return text or _fallback_template(prompt)
    except Exception as e:
        logger.exception(f"[MCP/OpenAI Error] {e}")
        return _fallback_template(prompt)


# -------------------------------------------------------------------
# Strict JSON generation with retries (for code-gen)
# -------------------------------------------------------------------
def _backoff_delays() -> List[float]:
    """Small jittered exponential backoff sequence."""
    return [d + random.uniform(0, 0.5) for d in (0.5, 1.0, 2.0, 4.0)]


def generate_json(
    prompt: str,
    *,
    system: Optional[str] = None,
    temperature: float = 0.15,
    max_output_tokens: int = 40000,
) -> Dict[str, Any]:
    client = _get_client()
    if client is None:
        logger.warning("[MCP] LLM unavailable; returning fallback JSON.")
        return {"files": [], "notes": ["LLM disabled or no API key"], "raw": _fallback_template(prompt)}

    sys_prompt = (system or "Return valid JSON ONLY per specification. No extra text.").strip()
    messages = [
        {"role": "system", "content": sys_prompt},
        {"role": "user", "content": prompt},
    ]

    last_err = None
    for attempt, delay in enumerate([0.0] + _backoff_delays(), start=1):
        if delay:
            time.sleep(delay)
        try:
            logger.info(f"[MCP → OpenAI JSON] attempt={attempt} model={settings.OPENAI_MODEL} (chat.completions)")
            # Try strict JSON with response_format
            try:
                resp = client.chat.completions.create(
                    model=settings.OPENAI_MODEL,
                    messages=messages,
                    response_format={"type": "json_object"},  # may not exist on very old SDKs
                    temperature=temperature,
                    max_tokens=min(max_output_tokens, 12000),            # chat API uses max_tokens
                )
            except TypeError as te:
                # Fallback: no response_format support, rely on instruction only
                logger.warning(f"[MCP/OpenAI JSON] response_format unsupported: {te} → falling back without it")
                resp = client.chat.completions.create(
                    model=settings.OPENAI_MODEL,
                    messages=messages,
                    temperature=temperature,
                    max_tokens=max_output_tokens,
                )

            text = (resp.choices[0].message.content or "").strip()
            logger.info(f"[OpenAI → MCP] JSON candidate len={len(text)}")
            return json.loads(text)

        except Exception as e:
            last_err = e
            logger.warning(f"[MCP/OpenAI JSON Error] attempt={attempt}: {e}")

    # Salvage JSON if embedded in the error text
    try:
        s = str(last_err)
        i1, i2 = s.find("{"), s.rfind("}")
        if i1 != -1 and i2 != -1:
            return json.loads(s[i1:i2+1])
    except Exception:
        pass

    logger.error(f"[MCP] All OpenAI JSON attempts failed: {last_err}")
    return {"files": [], "notes": [f"OpenAI JSON call failed: {last_err}"], "error": str(last_err) if last_err else "unknown"}
