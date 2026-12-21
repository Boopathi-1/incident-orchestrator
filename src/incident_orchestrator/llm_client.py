"""Gemini LLM client wrapper with structured JSON output and deterministic mock fallback."""

from __future__ import annotations

import json
import os
from typing import Any, TypeVar

from pydantic import BaseModel

from .config import Settings

T = TypeVar("T", bound=BaseModel)


class GeminiOrchestratorLLM:
    """Thin, reliable wrapper over google-genai with deterministic test/offline fallback."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._api_key = settings.gemini_api_key or os.environ.get("GEMINI_API_KEY")
        self._client: Any = None
        if self._api_key:
            try:
                from google import genai  # local import so mock mode works even without network

                self._client = genai.Client(api_key=self._api_key)
            except Exception:
                self._client = None

    def is_live_available(self, requested_mode: str | None = None) -> bool:
        mode = requested_mode or self.settings.orchestrator_mode
        if mode == "mock":
            return False
        return self._client is not None

    def generate_structured(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        response_model: type[T],
        fallback_factory: Any,
        requested_mode: str | None = None,
    ) -> tuple[T, str]:
        """Call Gemini for structured JSON matching `response_model`, or use fallback."""
        if not self.is_live_available(requested_mode):
            return fallback_factory(), "mock-deterministic"

        try:
            from google.genai import types

            response = self._client.models.generate_content(
                model=self.settings.gemini_model,
                contents=user_prompt,
                config=types.GenerateContentConfig(
                    system_instruction=system_prompt,
                    response_mime_type="application/json",
                    response_schema=response_model,
                    temperature=0.1,
                ),
            )
            raw_text = (response.text or "").strip()
            if not raw_text:
                raise ValueError("Empty response text from Gemini")
            parsed = response_model.model_validate_json(raw_text)
            return parsed, f"gemini:{self.settings.gemini_model}"
        except Exception:
            # Graceful resilience fallback so orchestration completes even on transient API errors
            return fallback_factory(), "fallback-deterministic"
