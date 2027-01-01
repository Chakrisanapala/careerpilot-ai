from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Optional

import httpx

from app.config import get_settings

logger = logging.getLogger(__name__)


@dataclass
class LLMGenerationResult:
    text: str
    provider: str  # gemini | openai_compatible
    model_name: str


class LLMClient:
    """Configurable Gemini or OpenAI-compatible REST LLM client with strict timeouts."""

    def __init__(self) -> None:
        self.settings = get_settings()

    def active_provider(self, override: Optional[str] = None) -> str:
        pref = (override or self.settings.llm_provider or "auto").lower()
        if pref == "template":
            return "template_fallback"
        if pref == "gemini":
            return "gemini" if self.settings.gemini_configured else "template_fallback"
        if pref == "openai_compatible":
            return "openai_compatible" if self.settings.openai_compat_configured else "template_fallback"
        # auto
        if self.settings.gemini_configured:
            return "gemini"
        if self.settings.openai_compat_configured:
            return "openai_compatible"
        return "template_fallback"

    async def generate(self, system_prompt: str, user_prompt: str, override: Optional[str] = None) -> Optional[LLMGenerationResult]:
        provider = self.active_provider(override)
        if provider == "gemini":
            return await self._call_gemini(system_prompt, user_prompt)
        if provider == "openai_compatible":
            return await self._call_openai_compatible(system_prompt, user_prompt)
        return None

    async def _call_gemini(self, system_prompt: str, user_prompt: str) -> Optional[LLMGenerationResult]:
        model = self.settings.gemini_model or "gemini-2.0-flash"
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
        payload = {
            "system_instruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
            "generationConfig": {"temperature": 0.35, "maxOutputTokens": 900},
        }
        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                resp = await client.post(
                    url,
                    params={"key": self.settings.gemini_api_key},
                    json=payload,
                )
                resp.raise_for_status()
                data = resp.json()
                candidates = data.get("candidates") or []
                if not candidates:
                    return None
                parts = (candidates[0].get("content") or {}).get("parts") or []
                text = "\n".join(str(p.get("text") or "") for p in parts).strip()
                if not text:
                    return None
                return LLMGenerationResult(text=text, provider="gemini", model_name=model)
        except Exception as exc:
            logger.warning("Gemini API generation failed, falling back to local template: %s", exc)
            return None

    async def _call_openai_compatible(self, system_prompt: str, user_prompt: str) -> Optional[LLMGenerationResult]:
        base = self.settings.llm_base_url.rstrip("/")
        url = f"{base}/chat/completions" if not base.endswith("/chat/completions") else base
        model = self.settings.llm_model or "gpt-4o-mini"
        payload = {
            "model": model,
            "temperature": 0.35,
            "max_tokens": 900,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        headers = {"Authorization": f"Bearer {self.settings.llm_api_key}"}
        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                resp = await client.post(url, json=payload, headers=headers)
                resp.raise_for_status()
                data = resp.json()
                choices = data.get("choices") or []
                if not choices:
                    return None
                text = str((choices[0].get("message") or {}).get("content") or "").strip()
                if not text:
                    return None
                return LLMGenerationResult(text=text, provider="openai_compatible", model_name=model)
        except Exception as exc:
            logger.warning("OpenAI-compatible LLM failed, falling back to local template: %s", exc)
            return None
