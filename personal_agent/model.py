from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol


@dataclass
class ModelResponse:
    content: list[dict[str, Any]]
    stop_reason: str | None


class ModelClient(Protocol):
    def complete(
        self,
        *,
        system: str,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None,
        max_tokens: int,
    ) -> ModelResponse: ...


class AnthropicModelClient:
    """Thin adapter that keeps Anthropic SDK objects out of the agent core."""

    def __init__(self, *, api_key: str, model_id: str, base_url: str | None = None):
        from anthropic import Anthropic

        kwargs: dict[str, Any] = {"api_key": api_key}
        if base_url:
            kwargs["base_url"] = base_url
        self._client = Anthropic(**kwargs)
        self._model_id = model_id

    def complete(
        self,
        *,
        system: str,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None,
        max_tokens: int,
    ) -> ModelResponse:
        kwargs: dict[str, Any] = {
            "model": self._model_id,
            "system": system,
            "messages": messages,
            "max_tokens": max_tokens,
        }
        if tools:
            kwargs["tools"] = tools
        response = self._client.messages.create(**kwargs)
        return ModelResponse(
            content=[self._serialize_block(block) for block in response.content],
            stop_reason=response.stop_reason,
        )

    @staticmethod
    def _serialize_block(block: Any) -> dict[str, Any]:
        if block.type == "text":
            return {"type": "text", "text": block.text}
        if block.type == "thinking":
            return {
                "type": "thinking",
                "thinking": block.thinking,
                "signature": block.signature,
            }
        if block.type == "redacted_thinking":
            return {"type": "redacted_thinking", "data": block.data}
        if block.type == "tool_use":
            return {
                "type": "tool_use",
                "id": block.id,
                "name": block.name,
                "input": dict(block.input),
            }
        if hasattr(block, "model_dump"):
            return block.model_dump(exclude_none=True)
        return {"type": block.type, "text": str(block)}
