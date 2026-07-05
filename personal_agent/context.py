from __future__ import annotations

import json
from typing import Any

from .model import ModelClient


def estimate_chars(messages: list[dict[str, Any]]) -> int:
    return len(json.dumps(_without_image_data(messages), ensure_ascii=False, default=str))


def _without_image_data(value: Any) -> Any:
    """Replace base64 image payloads before estimating or summarizing text context."""
    if isinstance(value, list):
        return [_without_image_data(item) for item in value]
    if isinstance(value, dict):
        if value.get("type") == "image":
            source = value.get("source", {})
            return {
                "type": "image",
                "source": {
                    "type": source.get("type", "base64"),
                    "media_type": source.get("media_type", "image/jpeg"),
                    "data": "[image omitted]",
                },
            }
        return {key: _without_image_data(item) for key, item in value.items()}
    return value


class ContextManager:
    def __init__(self, char_limit: int):
        self.char_limit = char_limit

    def compact_if_needed(
        self,
        messages: list[dict[str, Any]],
        *,
        model: ModelClient,
        max_tokens: int,
    ) -> list[dict[str, Any]]:
        if estimate_chars(messages) <= self.char_limit:
            return messages

        tail_start = max(0, len(messages) - 6)
        # Never split an assistant tool_use from the following user tool_result.
        if (
            0 < tail_start < len(messages)
            and self._is_tool_result_message(messages[tail_start])
            and self._has_tool_use(messages[tail_start - 1])
        ):
            tail_start -= 1
        earlier = messages[:tail_start]
        recent = messages[tail_start:]
        if not earlier:
            # A single very large current turn cannot safely be summarized away.
            return messages

        response = model.complete(
            system="你负责压缩 Agent 对话上下文，不执行任务。",
            messages=[
                {
                    "role": "user",
                    "content": (
                        "请将以下历史压缩为可供 Agent 继续工作的中文摘要。必须保留："
                        "当前目标、用户约束、关键决定、已修改文件、工具结果和剩余工作。\n\n"
                        + json.dumps(
                            _without_image_data(earlier),
                            ensure_ascii=False,
                            default=str,
                        )
                    ),
                }
            ],
            tools=None,
            max_tokens=min(max_tokens, 2_000),
        )
        summary = "\n".join(
            block.get("text", "")
            for block in response.content
            if block.get("type") == "text"
        ).strip()
        if not summary:
            summary = "较早的对话已压缩，但模型未返回摘要。"
        summary_text = f"[较早对话摘要]\n{summary}"
        if recent and recent[0].get("role") == "user" and isinstance(
            recent[0].get("content"), str
        ):
            recent = [
                {**recent[0], "content": summary_text + "\n\n" + recent[0]["content"]},
                *recent[1:],
            ]
            return recent
        return [{"role": "user", "content": summary_text}, *recent]

    @staticmethod
    def _has_tool_use(message: dict[str, Any]) -> bool:
        content = message.get("content")
        return (
            message.get("role") == "assistant"
            and isinstance(content, list)
            and any(
                isinstance(block, dict) and block.get("type") == "tool_use"
                for block in content
            )
        )

    @staticmethod
    def _is_tool_result_message(message: dict[str, Any]) -> bool:
        content = message.get("content")
        return (
            message.get("role") == "user"
            and isinstance(content, list)
            and any(
                isinstance(block, dict) and block.get("type") == "tool_result"
                for block in content
            )
        )
