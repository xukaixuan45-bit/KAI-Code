#!/usr/bin/env python3
from __future__ import annotations

import getpass
import os
import re
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
ENV_PATH = PROJECT_ROOT / ".env"
TEMPLATE_PATH = PROJECT_ROOT / ".env.example"

DEFAULT_MODEL = "deepseek-v4-flash"
DEFAULT_BASE_URL = "https://api.deepseek.com/anthropic"


def read_env_value(text: str, name: str) -> str:
    """Read a simple dotenv assignment without evaluating its contents."""
    pattern = re.compile(rf"^\s*{re.escape(name)}\s*=\s*(.*)$")
    for line in text.splitlines():
        match = pattern.match(line)
        if not match:
            continue
        value = match.group(1).strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
            value = value[1:-1]
        return value
    return ""


def _quote_env_value(value: str) -> str:
    if "\n" in value or "\r" in value:
        raise ValueError("配置值不能包含换行符")
    escaped = value.replace("\\", "\\\\").replace('"', '\\"')
    return f'"{escaped}"'


def upsert_env_value(text: str, name: str, value: str) -> str:
    """Replace one dotenv assignment, or append it when absent."""
    replacement = f"{name}={_quote_env_value(value)}"
    pattern = re.compile(rf"^\s*{re.escape(name)}\s*=.*$")
    lines = text.splitlines()
    for index, line in enumerate(lines):
        if pattern.match(line):
            lines[index] = replacement
            break
    else:
        if lines and lines[-1]:
            lines.append("")
        lines.append(replacement)
    return "\n".join(lines).rstrip() + "\n"


def prepare_env_text(text: str, api_key: str) -> str:
    text = upsert_env_value(text, "ANTHROPIC_API_KEY", api_key)

    model = read_env_value(text, "MODEL_ID")
    if not model:
        model = DEFAULT_MODEL
        text = upsert_env_value(text, "MODEL_ID", model)

    if model.lower().startswith("deepseek") and not read_env_value(
        text, "ANTHROPIC_BASE_URL"
    ):
        text = upsert_env_value(text, "ANTHROPIC_BASE_URL", DEFAULT_BASE_URL)

    if not read_env_value(text, "AGENT_WORKSPACE"):
        text = upsert_env_value(text, "AGENT_WORKSPACE", "workspace")
    if not read_env_value(text, "AGENT_PROFILE"):
        text = upsert_env_value(text, "AGENT_PROFILE", "code")
    return text


def main() -> int:
    if ENV_PATH.exists():
        text = ENV_PATH.read_text(encoding="utf-8")
    elif TEMPLATE_PATH.exists():
        text = TEMPLATE_PATH.read_text(encoding="utf-8")
    else:
        text = ""

    api_key = read_env_value(text, "ANTHROPIC_API_KEY")
    if not api_key:
        print()
        print("首次启动需要配置模型。默认使用 DeepSeek。")
        print("API Key 只会保存在本机 .env 文件中，输入时不会显示。")
        try:
            api_key = getpass.getpass("请输入 DeepSeek API Key：").strip()
        except (EOFError, KeyboardInterrupt):
            print("\n已取消配置。")
            return 1
        if not api_key:
            print("API Key 不能为空。")
            return 1

    updated = prepare_env_text(text, api_key)
    if updated != text or not ENV_PATH.exists():
        ENV_PATH.write_text(updated, encoding="utf-8")
        os.chmod(ENV_PATH, 0o600)
        print("运行配置已保存。")
    else:
        print("运行配置已就绪。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
