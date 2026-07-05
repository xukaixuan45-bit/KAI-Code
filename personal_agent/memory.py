from __future__ import annotations

import json
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any


class MemoryStore:
    """Simple, inspectable JSON memory store for explicit long-term memories."""

    def __init__(self, path: Path):
        self.path = path

    def _read(self, *, strict: bool = False) -> list[dict[str, Any]]:
        if not self.path.exists():
            return []
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError) as exc:
            if strict:
                raise ValueError(f"memory store is corrupted: {exc}") from exc
            return []
        if not isinstance(data, list):
            if strict:
                raise ValueError("memory store is corrupted: root must be a list")
            return []
        return data

    def all(self) -> list[dict[str, Any]]:
        return self._read()

    def remember(self, content: str, category: str = "preference") -> str:
        content = content.strip()
        if not content:
            return "Error: memory content cannot be empty"
        lowered = content.lower()
        sensitive_markers = (
            "api_key",
            "api key",
            "password",
            "passwd",
            "密码",
            "token=",
            "secret=",
            "sk-ant-",
        )
        if any(marker in lowered for marker in sensitive_markers):
            return "Error: refusing to store possible secret or credential"
        try:
            memories = self._read(strict=True)
        except ValueError as exc:
            return f"Error: {exc}; original file was not modified"
        if any(item.get("content") == content for item in memories):
            return "Memory already exists"
        memories.append(
            {
                "content": content,
                "category": category,
                "created_at": datetime.now(UTC).isoformat(),
            }
        )
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(
            json.dumps(memories, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        return "Memory saved"

    def relevant(self, query: str, limit: int = 8) -> list[dict[str, Any]]:
        memories = self._read()
        if not memories:
            return []
        words = self._search_terms(query)

        def score(item: dict[str, Any]) -> int:
            text = str(item.get("content", "")).lower()
            return sum(len(word) for word in words if word in text)

        ranked = sorted(
            enumerate(memories),
            key=lambda pair: (score(pair[1]), pair[0]),
            reverse=True,
        )
        matched = [item for _, item in ranked if score(item) > 0]
        if matched:
            return matched[:limit]
        return memories[-min(limit, 3) :]

    @staticmethod
    def _search_terms(text: str) -> set[str]:
        terms = {
            word.lower()
            for word in re.findall(r"[A-Za-z0-9_]+", text)
            if len(word) >= 2
        }
        for sequence in re.findall(r"[\u4e00-\u9fff]+", text):
            if len(sequence) == 1:
                terms.add(sequence)
                continue
            terms.update(
                sequence[index:index + 2]
                for index in range(len(sequence) - 1)
            )
        return terms
