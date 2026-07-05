from __future__ import annotations

import json
from pathlib import Path

import pytest

from personal_agent.config import AgentConfig
from personal_agent.loop import PersonalAgent
from personal_agent.memory import MemoryStore
from personal_agent.model import ModelResponse
from personal_agent.permissions import (
    PermissionAction,
    PermissionPolicy,
)
from personal_agent.skills import SkillRegistry
from personal_agent.tools import ToolRegistry


class SequenceModel:
    def __init__(self, outcomes):
        self.outcomes = list(outcomes)
        self.calls = []

    def complete(self, **kwargs):
        self.calls.append(kwargs)
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


def make_config(tmp_path: Path) -> AgentConfig:
    return AgentConfig(
        app_dir=tmp_path,
        workspace=tmp_path / "workspace",
        state_dir=tmp_path / "state",
        skills_dir=tmp_path / "skills",
        model_id="fake",
        api_key="fake",
        base_url=None,
        max_tool_rounds=5,
        context_char_limit=100_000,
    )


def make_tools(tmp_path: Path) -> ToolRegistry:
    workspace = tmp_path / "workspace"
    state = tmp_path / "state"
    skills_dir = tmp_path / "skills"
    workspace.mkdir()
    skills_dir.mkdir()
    return ToolRegistry(
        workspace=workspace,
        state_dir=state,
        memories=MemoryStore(state / "memories.json"),
        skills=SkillRegistry(skills_dir),
    )


@pytest.mark.parametrize(
    "command",
    [
        'bash -c "rm -rf important"',
        "env rm -rf important",
        'python -c "import shutil; shutil.rmtree(\'important\')"',
        "git reset --hard HEAD~1",
        "git clean -fd",
    ],
)
def test_permission_denies_wrapped_or_destructive_commands(command):
    decision = PermissionPolicy().evaluate("run_command", {"command": command})

    assert decision.action == PermissionAction.DENY


def test_existing_file_requires_hash_before_full_overwrite(tmp_path):
    tools = make_tools(tmp_path)
    assert tools.write_file("note.txt", "original").startswith("Wrote")

    rejected = tools.write_file("note.txt", "replacement")
    info = json.loads(tools.file_info("note.txt"))
    accepted = tools.write_file(
        "note.txt",
        "replacement",
        expected_sha256=info["sha256"],
    )

    assert rejected.startswith("Error:")
    assert accepted.startswith("Wrote")
    assert (tmp_path / "workspace" / "note.txt").read_text() == "replacement"


def test_transient_model_failure_is_retried(tmp_path):
    model = SequenceModel([
        ConnectionError("temporary"),
        ModelResponse(
            content=[{"type": "text", "text": "recovered"}],
            stop_reason="end_turn",
        ),
    ])
    agent = PersonalAgent(make_config(tmp_path), model=model)

    assert agent.ask("hello") == "recovered"
    assert len(model.calls) == 2


def test_terminal_model_failure_rolls_back_current_turn(tmp_path):
    model = SequenceModel([RuntimeError("fatal")])
    agent = PersonalAgent(make_config(tmp_path), model=model)

    with pytest.raises(RuntimeError, match="fatal"):
        agent.ask("do not retain me")

    assert agent.history == []


def test_max_tokens_response_is_not_reported_as_normal_completion(tmp_path):
    model = SequenceModel([
        ModelResponse(
            content=[{"type": "text", "text": "partial"}],
            stop_reason="max_tokens",
        )
    ])
    agent = PersonalAgent(make_config(tmp_path), model=model)

    answer = agent.ask("long task")

    assert "partial" in answer
    assert "输出上限" in answer


def test_chinese_memory_retrieval_matches_relevant_older_preference(tmp_path):
    store = MemoryStore(tmp_path / "memories.json")
    for content in [
        "用户喜欢简洁回答",
        "项目使用Python",
        "电脑是Mac",
        "常用pytest",
        "代码遵循PEP8",
    ]:
        store.remember(content)

    relevant = store.relevant("以后请给我简洁回答")

    assert relevant[0]["content"] == "用户喜欢简洁回答"


def test_corrupted_memory_is_not_silently_overwritten(tmp_path):
    path = tmp_path / "memories.json"
    path.write_text("{broken", encoding="utf-8")
    store = MemoryStore(path)

    result = store.remember("new memory")

    assert result.startswith("Error:")
    assert path.read_text(encoding="utf-8") == "{broken"


def test_repo_listing_ignores_dependency_and_git_directories(tmp_path):
    tools = make_tools(tmp_path)
    workspace = tmp_path / "workspace"
    workspace.joinpath("src").mkdir()
    workspace.joinpath("src/app.py").write_text("print('ok')")
    workspace.joinpath(".git").mkdir()
    workspace.joinpath(".git/secret").write_text("secret")
    workspace.joinpath("node_modules").mkdir()
    workspace.joinpath("node_modules/pkg.js").write_text("large")

    files = tools.list_files()

    assert "src/app.py" in files
    assert ".git/secret" not in files
    assert "node_modules/pkg.js" not in files


def test_read_file_supports_line_ranges_without_loading_whole_result(tmp_path):
    tools = make_tools(tmp_path)
    (tmp_path / "workspace" / "lines.txt").write_text("one\ntwo\nthree\n")

    result = tools.read_file("lines.txt", start_line=2, limit=1)

    assert result == "two"


def test_code_profile_does_not_expose_desktop_control_tools(tmp_path):
    config = make_config(tmp_path)
    object.__setattr__(config, "profile", "code")
    model = SequenceModel([
        ModelResponse(
            content=[{"type": "text", "text": "done"}],
            stop_reason="end_turn",
        )
    ])
    agent = PersonalAgent(config, model=model)

    agent.ask("inspect code")
    names = {tool["name"] for tool in model.calls[0]["tools"]}

    assert "read_file" in names
    assert "open_application" not in names
    assert "type_text" not in names


def test_duplicate_skill_names_are_rejected(tmp_path):
    for directory in ("one", "two"):
        skill = tmp_path / directory
        skill.mkdir()
        skill.joinpath("SKILL.md").write_text(
            "---\nname: duplicate\ndescription: duplicate\n---\n",
            encoding="utf-8",
        )

    with pytest.raises(ValueError, match="Duplicate skill name"):
        SkillRegistry(tmp_path)
