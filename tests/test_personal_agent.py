from __future__ import annotations

import importlib.util
from pathlib import Path
from typing import Any

from personal_agent.computer import MacComputerTools
from personal_agent.config import AgentConfig
from personal_agent.context import ContextManager
from personal_agent.loop import PersonalAgent
from personal_agent.memory import MemoryStore
from personal_agent.model import ModelResponse
from personal_agent.permissions import (
    PermissionAction,
    PermissionPolicy,
)
from personal_agent.skills import SkillRegistry
from personal_agent.tools import ToolRegistry


class FakeModel:
    def __init__(self, responses: list[ModelResponse]):
        self.responses = responses
        self.calls = []

    def complete(self, **kwargs):
        self.calls.append(kwargs)
        return self.responses.pop(0)


class FakeComputerTools:
    definitions = [
        {
            "name": "observe_screen",
            "description": "",
            "input_schema": {"type": "object", "properties": {}},
        },
        {
            "name": "open_application",
            "description": "",
            "input_schema": {
                "type": "object",
                "properties": {"name": {"type": "string"}},
            },
        },
    ]

    def __init__(self):
        self.executed: list[tuple[str, dict[str, Any]]] = []

    def execute(self, name, arguments):
        self.executed.append((name, arguments))
        if name == "observe_screen":
            return [
                {"type": "text", "text": "screen"},
                {
                    "type": "image",
                    "source": {
                        "type": "base64",
                        "media_type": "image/jpeg",
                        "data": "ZmFrZQ==",
                    },
                },
            ]
        return "done"


def make_config(tmp_path: Path) -> AgentConfig:
    return AgentConfig(
        app_dir=tmp_path,
        workspace=tmp_path / "workspace",
        state_dir=tmp_path / "state",
        skills_dir=tmp_path / "skills",
        model_id="fake-model",
        api_key="fake-key",
        base_url=None,
        max_tool_rounds=5,
        context_char_limit=100_000,
    )


def make_tools(tmp_path: Path) -> ToolRegistry:
    workspace = tmp_path / "workspace"
    state = tmp_path / "state"
    skills = tmp_path / "skills"
    workspace.mkdir()
    skills.mkdir()
    return ToolRegistry(
        workspace=workspace,
        state_dir=state,
        memories=MemoryStore(state / "memories.json"),
        skills=SkillRegistry(skills),
    )


def test_agent_executes_tool_and_returns_final_text(tmp_path):
    model = FakeModel([
        ModelResponse(
            content=[{
                "type": "tool_use",
                "id": "tool-1",
                "name": "write_file",
                "input": {"path": "note.txt", "content": "hello"},
            }],
            stop_reason="tool_use",
        ),
        ModelResponse(
            content=[{"type": "text", "text": "已经写好了。"}],
            stop_reason="end_turn",
        ),
    ])
    agent = PersonalAgent(
        make_config(tmp_path),
        model=model,
        approval_callback=lambda *_: False,
    )

    answer = agent.ask("创建一条笔记")

    assert answer == "已经写好了。"
    assert (tmp_path / "workspace" / "note.txt").read_text() == "hello"
    tool_result = next(
        block
        for message in model.calls[1]["messages"]
        if isinstance(message.get("content"), list)
        for block in message["content"]
        if block.get("type") == "tool_result"
    )
    assert tool_result["tool_use_id"] == "tool-1"


def test_workspace_tools_reject_path_and_pattern_escape(tmp_path):
    tools = make_tools(tmp_path)

    assert tools.execute("read_file", {"path": "../secret.txt"}).startswith("Error:")
    assert tools.execute("list_files", {"pattern": "../*"}).startswith("Error:")
    assert tools.execute(
        "search_text", {"query": "secret", "pattern": "../*"}
    ).startswith("Error:")


def test_permission_policy_denies_dangerous_and_asks_for_other_commands():
    policy = PermissionPolicy()

    denied = policy.evaluate("run_command", {"command": "/bin/rm note.txt"})
    normal = policy.evaluate("run_command", {"command": "python -V"})

    assert denied.action == PermissionAction.DENY
    assert normal.action == PermissionAction.ASK


def test_memory_persists_and_rejects_secrets(tmp_path):
    store = MemoryStore(tmp_path / "memories.json")

    assert store.remember("我喜欢简洁的中文回答") == "Memory saved"
    assert store.remember("API_KEY=secret").startswith("Error:")
    assert store.all()[0]["content"] == "我喜欢简洁的中文回答"


def test_skill_catalog_and_on_demand_loading(tmp_path):
    directory = tmp_path / "skills"
    skill_dir = directory / "writing"
    skill_dir.mkdir(parents=True)
    skill_dir.joinpath("SKILL.md").write_text(
        "---\nname: writing\ndescription: 帮助写作\n---\n\n# Writing\n",
        encoding="utf-8",
    )

    registry = SkillRegistry(directory)

    assert "writing: 帮助写作" in registry.catalog()
    assert "# Writing" in registry.load("writing")


def test_context_compaction_keeps_tool_pair_together():
    model = FakeModel([
        ModelResponse(
            content=[{"type": "text", "text": "保留目标和约束"}],
            stop_reason="end_turn",
        )
    ])
    messages = [
        {"role": "user", "content": "old " * 100},
        {
            "role": "assistant",
            "content": [{
                "type": "tool_use",
                "id": "t1",
                "name": "read_file",
                "input": {"path": "a.txt"},
            }],
        },
        {
            "role": "user",
            "content": [{
                "type": "tool_result",
                "tool_use_id": "t1",
                "content": "result",
            }],
        },
        {"role": "assistant", "content": [{"type": "text", "text": "1"}]},
        {"role": "user", "content": "2"},
        {"role": "assistant", "content": [{"type": "text", "text": "3"}]},
        {"role": "user", "content": "4"},
        {"role": "assistant", "content": [{"type": "text", "text": "5"}]},
    ]

    compacted = ContextManager(char_limit=10).compact_if_needed(
        messages, model=model, max_tokens=8_000
    )

    assert compacted[1]["content"][0]["type"] == "tool_use"
    assert compacted[2]["content"][0]["type"] == "tool_result"


def test_personal_agent_can_return_screen_image_to_model(tmp_path):
    model = FakeModel([
        ModelResponse(
            content=[{
                "type": "tool_use",
                "id": "screen-1",
                "name": "observe_screen",
                "input": {},
            }],
            stop_reason="tool_use",
        ),
        ModelResponse(
            content=[{"type": "text", "text": "我看到了屏幕。"}],
            stop_reason="end_turn",
        ),
    ])
    computer = FakeComputerTools()
    agent = PersonalAgent(
        make_config(tmp_path),
        model=model,
        computer_tools=computer,
    )

    answer = agent.ask("看看屏幕")

    assert answer == "我看到了屏幕。"
    assert computer.executed == [("observe_screen", {})]
    tool_result = next(
        block
        for message in model.calls[1]["messages"]
        if isinstance(message.get("content"), list)
        for block in message["content"]
        if block.get("type") == "tool_result"
    )
    assert tool_result["content"][1]["type"] == "image"


def test_computer_control_respects_user_denial(tmp_path):
    model = FakeModel([
        ModelResponse(
            content=[{
                "type": "tool_use",
                "id": "open-1",
                "name": "open_application",
                "input": {"name": "Safari"},
            }],
            stop_reason="tool_use",
        ),
        ModelResponse(
            content=[{"type": "text", "text": "操作已取消。"}],
            stop_reason="end_turn",
        ),
    ])
    computer = FakeComputerTools()
    agent = PersonalAgent(
        make_config(tmp_path),
        model=model,
        computer_tools=computer,
        approval_callback=lambda *_: False,
    )

    agent.ask("打开 Safari")

    assert computer.executed == []


def test_computer_tool_rejects_local_url_and_blind_click(tmp_path):
    tools = MacComputerTools(tmp_path)

    assert tools.open_url("file:///etc/passwd").startswith("Error:")
    assert tools.click_at(10, 20).startswith("Error:")


def test_cli_has_kai_code_programming_agent_welcome(monkeypatch):
    app_dir = Path(__file__).parents[1]
    monkeypatch.syspath_prepend(str(app_dir))
    spec = importlib.util.spec_from_file_location("kai_code_main", app_dir / "main.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    assert hasattr(module, "WELCOME_MESSAGE")
    welcome = module.WELCOME_MESSAGE
    assert "KAI Code" in welcome
    assert "编程 Agent" in welcome
    assert "TDD" in welcome
    assert "调试" in welcome
