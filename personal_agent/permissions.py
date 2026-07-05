from __future__ import annotations

import shlex
from dataclasses import dataclass
from enum import StrEnum
from typing import Any


class PermissionAction(StrEnum):
    ALLOW = "allow"
    ASK = "ask"
    DENY = "deny"


@dataclass(frozen=True)
class PermissionDecision:
    action: PermissionAction
    reason: str = ""


class PermissionPolicy:
    """Explicit policy: filesystem tools are sandboxed; commands always need approval."""

    SAFE_TOOLS = {
        "list_files",
        "read_file",
        "file_info",
        "search_text",
        "write_file",
        "edit_file",
        "todo_write",
        "remember",
        "load_skill",
        "load_skill_resource",
        "observe_screen",
        "get_active_app",
    }
    COMPUTER_CONTROL_REASONS = {
        "open_application": "即将打开一个本地应用",
        "open_url": "即将用默认浏览器打开网页",
        "click_at": "即将在当前屏幕执行点击",
        "type_text": "即将向当前窗口输入文本",
        "press_key": "即将向当前窗口发送按键或快捷键",
    }
    DENIED_EXECUTABLES = {
        "sudo",
        "su",
        "rm",
        "shutdown",
        "reboot",
        "mkfs",
        "dd",
        "diskutil",
    }
    DENIED_WRAPPERS = {"bash", "sh", "zsh", "fish", "env", "xargs"}
    INLINE_CODE_FLAGS = {
        "python": "-c",
        "python3": "-c",
        "node": "-e",
        "ruby": "-e",
        "perl": "-e",
    }
    DESTRUCTIVE_GIT_COMMANDS = {"clean", "reset", "restore"}

    def evaluate(self, tool_name: str, arguments: dict[str, Any]) -> PermissionDecision:
        if tool_name in self.SAFE_TOOLS:
            return PermissionDecision(PermissionAction.ALLOW)

        if tool_name in self.COMPUTER_CONTROL_REASONS:
            if tool_name == "type_text" and not str(arguments.get("text", "")):
                return PermissionDecision(PermissionAction.DENY, "输入内容不能为空")
            return PermissionDecision(
                PermissionAction.ASK,
                self.COMPUTER_CONTROL_REASONS[tool_name],
            )

        if tool_name != "run_command":
            return PermissionDecision(PermissionAction.DENY, "未知工具")

        command = str(arguments.get("command", "")).strip()
        try:
            parts = shlex.split(command)
        except ValueError:
            return PermissionDecision(PermissionAction.DENY, "命令格式无效")
        if not parts:
            return PermissionDecision(PermissionAction.DENY, "命令不能为空")
        executable = parts[0].rsplit("/", 1)[-1]
        if executable in self.DENIED_EXECUTABLES:
            return PermissionDecision(
                PermissionAction.DENY,
                f"禁止执行高风险程序：{executable}",
            )
        if executable in self.DENIED_WRAPPERS:
            return PermissionDecision(
                PermissionAction.DENY,
                f"禁止通过包装器执行任意命令：{executable}",
            )
        inline_flag = self.INLINE_CODE_FLAGS.get(executable)
        if inline_flag and inline_flag in parts[1:]:
            return PermissionDecision(
                PermissionAction.DENY,
                f"禁止通过 {executable} {inline_flag} 执行内联代码",
            )
        if executable == "git":
            subcommand = next(
                (part for part in parts[1:] if not part.startswith("-")),
                "",
            )
            if subcommand in self.DESTRUCTIVE_GIT_COMMANDS:
                return PermissionDecision(
                    PermissionAction.DENY,
                    f"禁止破坏性 Git 操作：git {subcommand}",
                )
        if executable == "find" and "-delete" in parts:
            return PermissionDecision(
                PermissionAction.DENY,
                "禁止 find -delete",
            )
        return PermissionDecision(
            PermissionAction.ASK,
            "运行外部命令可能修改文件或启动程序",
        )
