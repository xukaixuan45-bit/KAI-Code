from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable
from typing import Any

Hook = Callable[..., str | None]


class HookManager:
    """Small event bus for behavior that should stay outside the agent loop."""

    def __init__(self) -> None:
        self._hooks: dict[str, list[Hook]] = defaultdict(list)

    def register(self, event: str, callback: Hook) -> None:
        self._hooks[event].append(callback)

    def trigger(self, event: str, *args: Any) -> str | None:
        for callback in self._hooks[event]:
            result = callback(*args)
            if result is not None:
                return result
        return None


def console_tool_log(name: str, arguments: dict[str, Any]) -> None:
    preview = repr(arguments)
    if len(preview) > 140:
        preview = preview[:137] + "..."
    print(f"\033[90m[tool] {name} {preview}\033[0m")
