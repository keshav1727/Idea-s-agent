"""LLM helpers shared by the content generators (client selection + JSON calls)."""

from __future__ import annotations
import json
import os
from typing import Any

from src.generator.llm_client import LLMClient, OllamaClient, OpenAIClient


SYSTEM_PROMPT = """You are an expert content strategist and copywriter.
Return ONLY valid JSON. No markdown, no explanation."""


def get_llm_client() -> tuple[LLMClient, str]:
    """Select the best available LLM backend."""
    backend = os.getenv("LLM_BACKEND", "ollama").lower()

    if backend == "openai" and os.getenv("OPENAI_API_KEY"):
        return OpenAIClient(), "openai"

    if backend == "ollama":
        try:
            import ollama
            result = ollama.list()
            if hasattr(result, "models"):
                available = result.models
            elif isinstance(result, dict):
                available = result.get("models", [])
            else:
                available = []
            if available:
                target = os.getenv("OLLAMA_MODEL", "llama3")
                def get_name(m):
                    return m.model if hasattr(m, "model") else (m.get("name", "") if isinstance(m, dict) else str(m))
                names = [get_name(m).split(":")[0] for m in available]
                if target in names:
                    return OllamaClient(target), f"ollama ({target})"
                return OllamaClient(get_name(available[0])), f"ollama ({get_name(available[0])})"
        except Exception:
            pass

    if os.getenv("OPENAI_API_KEY"):
        return OpenAIClient(), "openai"

    raise RuntimeError(
        "No LLM backend available. Install Ollama and run 'ollama pull llama3', "
        "or set OPENAI_API_KEY in .env"
    )


def _call_with_retry(client: LLMClient, prompt: str, expected_type: type, retries: int = 2, system: str = SYSTEM_PROMPT) -> Any:
    """Call LLM and parse JSON, retry on failure."""
    for attempt in range(retries + 1):
        try:
            raw = client.generate(prompt, system=system)
            cleaned = _extract_json(raw, expected_type)
            parsed = json.loads(cleaned)
            if not isinstance(parsed, expected_type):
                raise ValueError(f"Expected {expected_type.__name__}, got {type(parsed).__name__}")
            return parsed
        except Exception as e:
            if attempt < retries:
                print(f"  [generator] Parse failed ({e}), retrying...")
            else:
                print(f"  [generator] All attempts failed: {e}")
    return None


def _extract_json(text: str, expected_type: type) -> str:
    """Extract JSON from LLM response."""
    text = text.strip()
    if "```" in text:
        parts = text.split("```")
        for part in parts:
            part = part.strip()
            if part.startswith("json"):
                part = part[4:].strip()
            if part.startswith("{") or part.startswith("["):
                text = part
                break

    if expected_type == list:
        start = text.find("[")
        end = text.rfind("]")
        if start != -1 and end != -1:
            return text[start:end + 1]
    else:
        start = text.find("{")
        end = text.rfind("}")
        if start != -1 and end != -1:
            return text[start:end + 1]
    return text
