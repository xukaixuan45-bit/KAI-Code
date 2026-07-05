from __future__ import annotations

import copy
import time
from collections.abc import Callable
from typing import Any

from .computer import MacComputerTools, ToolContent
from .config import AgentConfig
from .context import ContextManager
from .hooks import HookManager, console_tool_log
from .memory import MemoryStore
from .model import AnthropicModelClient, ModelClient
from .permissions import PermissionAction, PermissionPolicy
from .prompts import build_system_prompt
from .skills import SkillRegistry
from .tools import ToolRegistry

ApprovalCallback = Callable[[str, dict[str, Any], str], bool]


def terminal_approval(tool_name: str, arguments: dict[str, Any], reason: str) -> bool:
    print(f"\n\033[33m需要确认：{reason}\033[0m")
    print(f"{tool_name}: {arguments}")
    answer = input("允许执行？[y/N] ").strip().lower()
    return answer in {"y", "yes"}


class PersonalAgent:
    def __init__(
        self,
        config: AgentConfig,
        *,
        model: ModelClient | None = None,
        computer_tools: MacComputerTools | None = None,
        approval_callback: ApprovalCallback = terminal_approval,
    ):
        config.prepare_directories()
        self.config = config
        self.model = model or AnthropicModelClient(
            api_key=config.api_key,
            model_id=config.model_id,
            base_url=config.base_url,
        )
        self.approval_callback = approval_callback
        self.memories = MemoryStore(config.state_dir / "memories.json")
        self.skills = SkillRegistry(config.skills_dir)
        self.tools = ToolRegistry(
            workspace=config.workspace,
            state_dir=config.state_dir,
            memories=self.memories,
            skills=self.skills,
        )
        self.computer_tools = computer_tools or MacComputerTools(
            config.state_dir / "computer",
            vision_enabled=config.vision_enabled,
        )
        self._computer_enabled = config.profile in {"desktop", "hybrid"}
        self._personal_tool_names = {
            definition["name"] for definition in self.tools.definitions
        }
        self.permissions = PermissionPolicy()
        self.hooks = HookManager()
        self.hooks.register("PreToolUse", console_tool_log)
        self.context = ContextManager(config.context_char_limit)
        self.history: list[dict[str, Any]] = []

    def clear_history(self) -> None:
        self.history.clear()

    def ask(self, query: str) -> str:
        query = query.strip()
        if not query:
            return ""
        history_before_turn = copy.deepcopy(self.history)
        self.history.append({"role": "user", "content": query})

        try:
            for _ in range(self.config.max_tool_rounds):
                self.history[:] = self.context.compact_if_needed(
                    self.history,
                    model=self.model,
                    max_tokens=self.config.max_tokens,
                )
                system = build_system_prompt(
                    workspace=self.config.workspace,
                    skills=self.skills,
                    memories=self.memories.relevant(query),
                    vision_enabled=self.config.vision_enabled,
                    profile=self.config.profile,
                )
                tool_definitions = self.tools.definitions
                if self._computer_enabled:
                    tool_definitions = (
                        tool_definitions + self.computer_tools.definitions
                    )
                response = self._complete_with_retry(
                    system=system,
                    messages=self.history,
                    tools=tool_definitions,
                    max_tokens=self.config.max_tokens,
                )
                self.history.append({
                    "role": "assistant",
                    "content": response.content,
                })

                tool_calls = [
                    block for block in response.content
                    if block.get("type") == "tool_use"
                ]
                if response.stop_reason != "tool_use" or not tool_calls:
                    self.hooks.trigger("Stop", self.history)
                    text = self._extract_text(response.content)
                    if response.stop_reason == "max_tokens":
                        suffix = "[已达到模型输出上限，回答可能不完整，请继续。]"
                        return f"{text}\n\n{suffix}".strip()
                    if not text:
                        return (
                            f"[模型停止原因：{response.stop_reason or 'unknown'}，"
                            "但没有返回文本。]"
                        )
                    return text

                results = [
                    self._execute_tool_call(block) for block in tool_calls
                ]
                if any(
                    self._contains_image(result.get("content"))
                    for result in results
                ):
                    self._discard_old_screenshot_images()
                self.history.append({"role": "user", "content": results})

            limit_message = (
                f"已达到单次请求的工具轮次上限（{self.config.max_tool_rounds}），"
                "任务可能尚未完成。请检查当前结果后继续。"
            )
            self.history.append({
                "role": "assistant",
                "content": [{"type": "text", "text": limit_message}],
            })
            return limit_message
        except Exception:
            self.history[:] = history_before_turn
            raise

    def _complete_with_retry(self, **kwargs: Any):
        for attempt in range(self.config.max_api_retries + 1):
            try:
                return self.model.complete(**kwargs)
            except Exception as exc:
                if (
                    attempt >= self.config.max_api_retries
                    or not self._is_retryable_model_error(exc)
                ):
                    raise
                delay = self.config.retry_base_delay * (2 ** attempt)
                if delay:
                    time.sleep(delay)
        raise RuntimeError("unreachable")

    @staticmethod
    def _is_retryable_model_error(exc: Exception) -> bool:
        if isinstance(exc, (ConnectionError, TimeoutError)):
            return True
        if exc.__class__.__name__ in {
            "APIConnectionError",
            "APITimeoutError",
            "RateLimitError",
            "InternalServerError",
        }:
            return True
        status_code = getattr(exc, "status_code", None)
        return status_code == 429 or (
            isinstance(status_code, int) and status_code >= 500
        )

    def _execute_tool_call(self, block: dict[str, Any]) -> dict[str, Any]:
        name = str(block.get("name", ""))
        arguments = block.get("input", {})
        if not isinstance(arguments, dict):
            arguments = {}
        self.hooks.trigger("PreToolUse", name, arguments)

        decision = self.permissions.evaluate(name, arguments)
        output: ToolContent
        if decision.action == PermissionAction.DENY:
            output = f"Permission denied: {decision.reason}"
        elif decision.action == PermissionAction.ASK and not self.approval_callback(
            name, arguments, decision.reason
        ):
            output = "Permission denied by user"
        else:
            if name in self._personal_tool_names:
                output = self.tools.execute(name, arguments)
            else:
                output = self.computer_tools.execute(name, arguments)

        self.hooks.trigger("PostToolUse", name, arguments, output)
        return {
            "type": "tool_result",
            "tool_use_id": block.get("id", "unknown"),
            "content": output,
        }

    @staticmethod
    def _extract_text(content: list[dict[str, Any]]) -> str:
        return "\n".join(
            str(block.get("text", ""))
            for block in content
            if block.get("type") == "text"
        ).strip()

    @staticmethod
    def _contains_image(content: Any) -> bool:
        return isinstance(content, list) and any(
            isinstance(item, dict) and item.get("type") == "image"
            for item in content
        )

    def _discard_old_screenshot_images(self) -> None:
        """Keep only the newest screen image in the conversation."""
        for message in self.history:
            content = message.get("content")
            if message.get("role") != "user" or not isinstance(content, list):
                continue
            for block in content:
                if not isinstance(block, dict) or block.get("type") != "tool_result":
                    continue
                nested = block.get("content")
                if not self._contains_image(nested):
                    continue
                if not isinstance(nested, list):
                    continue
                block["content"] = [
                    item for item in nested
                    if isinstance(item, dict) and item.get("type") == "text"
                ] + [{"type": "text", "text": "[旧屏幕截图已移除，请重新观察。]"}]
