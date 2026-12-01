"""Groq SDK client with strict Pydantic validation and zero secret leakage."""

from __future__ import annotations

import json
from typing import Any, Optional, Type, TypeVar

from pydantic import BaseModel

import config

T = TypeVar("T", bound=BaseModel)


class GroqReasoningClient:
    """Thin wrapper around Groq chat completions returning validated Pydantic models."""

    def __init__(self, api_key: Optional[str] = None, model: Optional[str] = None) -> None:
        self._api_key = (api_key if api_key is not None else config.GROQ_API_KEY).strip()
        self.model = (model or config.GROQ_MODEL).strip()

    def is_available(self) -> bool:
        return bool(self._api_key)

    def structured_reason(
        self,
        system_prompt: str,
        user_payload: dict[str, Any],
        response_model: Type[T],
    ) -> tuple[Optional[T], Optional[str]]:
        if not self._api_key:
            return None, "GROQ_API_KEY not configured"
        try:
            from groq import Groq

            client = Groq(api_key=self._api_key, timeout=20.0)
            resp = client.chat.completions.create(
                model=self.model,
                temperature=0.1,
                response_format={"type": "json_object"},
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": json.dumps(user_payload)},
                ],
            )
            content = resp.choices[0].message.content or "{}"
            parsed = json.loads(content)
            validated = response_model.model_validate(parsed)
            return validated, None
        except Exception as exc:
            return None, f"Groq reasoning fallback: {type(exc).__name__}"
