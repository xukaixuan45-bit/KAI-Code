#!/usr/bin/env python3
from __future__ import annotations

import json

from personal_agent import AgentConfig, PersonalAgent

HELP = """命令：
  /help       查看帮助
  /clear      清空当前对话（不会删除长期记忆）
  /todos      查看当前任务计划
  /memories   查看长期记忆
  /quit       退出
"""

WELCOME_MESSAGE = """
╭──────────────────────────────────────────────────────────────╮
│                     欢迎使用 KAI Code                        │
│                                                              │
│  我是你的专业编程 Agent 助手，可以帮助你：                   │
│  · 阅读、搜索、编写和重构代码                                │
│  · 澄清需求、设计方案并拆解实现计划                          │
│  · 使用 TDD 开发功能，运行测试并验证结果                     │
│  · 系统化调试问题，定位根因并修复 Bug                        │
│  · 审查代码与变更，检查安全、正确性和可维护性                │
│  · 按需调用 Superpowers 技能和本地开发工具                   │
╰──────────────────────────────────────────────────────────────╯
""".strip()


def _show_json(path) -> None:
    if not path.exists():
        print("(暂无数据)")
        return
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
        print(json.dumps(value, ensure_ascii=False, indent=2))
    except (json.JSONDecodeError, OSError) as exc:
        print(f"读取失败：{exc}")


def main() -> int:
    config = AgentConfig.from_env()
    try:
        config.validate()
    except ValueError as exc:
        print(exc)
        return 1

    agent = PersonalAgent(config)
    print(WELCOME_MESSAGE)
    print()
    print("输入 /help 查看命令，/quit 退出。")
    print(f"工作空间：{config.workspace}\n")

    while True:
        try:
            query = input("\033[36m你 > \033[0m").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not query:
            continue
        if query in {"/quit", "/exit", "q"}:
            break
        if query == "/help":
            print(HELP)
            continue
        if query == "/clear":
            agent.clear_history()
            print("当前对话已清空。")
            continue
        if query == "/todos":
            _show_json(config.state_dir / "todos.json")
            continue
        if query == "/memories":
            _show_json(config.state_dir / "memories.json")
            continue
        try:
            answer = agent.ask(query)
        except Exception as exc:
            print(f"\033[31m请求失败：{exc}\033[0m")
            continue
        print(f"\n\033[32mAgent >\033[0m {answer}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
