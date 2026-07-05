from __future__ import annotations

from pathlib import Path

import personal_agent.config as config_module
from personal_agent.computer import MacComputerTools
from personal_agent.memory import MemoryStore
from personal_agent.model import AnthropicModelClient
from personal_agent.prompts import build_system_prompt
from personal_agent.skills import SkillRegistry
from personal_agent.tools import ToolRegistry


def write_skill(root: Path, relative: str, name: str, body: str = "# Skill") -> Path:
    directory = root / relative
    directory.mkdir(parents=True)
    manifest = directory / "SKILL.md"
    manifest.write_text(
        f"---\nname: {name}\ndescription: test skill\n---\n\n{body}\n",
        encoding="utf-8",
    )
    return directory


def test_anthropic_adapter_preserves_thinking_block_for_tool_replay():
    class ThinkingBlock:
        type = "thinking"
        thinking = "private reasoning"
        signature = "signed-value"

    serialized = AnthropicModelClient._serialize_block(ThinkingBlock())

    assert serialized == {
        "type": "thinking",
        "thinking": "private reasoning",
        "signature": "signed-value",
    }


def test_skill_registry_discovers_nested_superpowers_skills(tmp_path):
    write_skill(
        tmp_path,
        "superpowers/brainstorming",
        "superpowers:brainstorming",
    )

    registry = SkillRegistry(tmp_path)

    assert "superpowers:brainstorming" in registry.catalog()


def test_skill_registry_loads_safe_relative_resources(tmp_path):
    skill_dir = write_skill(
        tmp_path,
        "superpowers/systematic-debugging",
        "superpowers:systematic-debugging",
    )
    skill_dir.joinpath("root-cause.md").write_text(
        "Trace backward from the failure.",
        encoding="utf-8",
    )
    registry = SkillRegistry(tmp_path)

    assert "Trace backward" in registry.load_resource(
        "superpowers:systematic-debugging",
        "root-cause.md",
    )
    assert registry.load_resource(
        "superpowers:systematic-debugging",
        "../../secret",
    ).startswith("Error:")


def test_superpowers_bootstrap_is_available_from_registry(tmp_path):
    write_skill(
        tmp_path,
        "superpowers/using-superpowers",
        "superpowers:using-superpowers",
        "Check applicable skills before acting.",
    )

    registry = SkillRegistry(tmp_path)

    assert "Check applicable skills" in registry.bootstrap()


def test_tool_registry_exposes_skill_resource_loader(tmp_path):
    workspace = tmp_path / "workspace"
    state = tmp_path / "state"
    skills_dir = tmp_path / "skills"
    workspace.mkdir()
    skill_dir = write_skill(
        skills_dir,
        "superpowers/debugging",
        "superpowers:debugging",
    )
    skill_dir.joinpath("reference.md").write_text("reference body", encoding="utf-8")
    skills = SkillRegistry(skills_dir)
    tools = ToolRegistry(
        workspace=workspace,
        state_dir=state,
        memories=MemoryStore(state / "memories.json"),
        skills=skills,
    )

    names = {definition["name"] for definition in tools.definitions}

    assert "load_skill_resource" in names
    assert tools.execute(
        "load_skill_resource",
        {"name": "superpowers:debugging", "path": "reference.md"},
    ) == "reference body"


def test_computer_tools_can_disable_vision_for_deepseek(tmp_path):
    tools = MacComputerTools(tmp_path, vision_enabled=False)
    names = {definition["name"] for definition in tools.definitions}

    assert "observe_screen" not in names
    assert "click_at" not in names
    assert "open_application" in names


def test_system_prompt_injects_superpowers_bootstrap(tmp_path):
    write_skill(
        tmp_path,
        "superpowers/using-superpowers",
        "superpowers:using-superpowers",
        "Always check relevant skills before acting.",
    )
    registry = SkillRegistry(tmp_path)

    prompt = build_system_prompt(
        workspace=tmp_path,
        skills=registry,
        memories=[],
        vision_enabled=False,
        profile="hybrid",
    )

    assert "Always check relevant skills before acting." in prompt
    assert "observe_screen 和 click_at 不可用" in prompt


def test_vendored_superpowers_core_is_discoverable():
    skills_dir = Path(__file__).parents[1] / "skills"
    registry = SkillRegistry(skills_dir)
    catalog = registry.catalog()

    expected = {
        "superpowers:using-superpowers",
        "superpowers:brainstorming",
        "superpowers:writing-plans",
        "superpowers:executing-plans",
        "superpowers:test-driven-development",
        "superpowers:systematic-debugging",
        "superpowers:verification-before-completion",
        "superpowers:receiving-code-review",
        "superpowers:requesting-code-review",
        "superpowers:writing-skills",
    }

    assert all(name in catalog for name in expected)


def test_deepseek_configuration_disables_unsupported_vision(monkeypatch, tmp_path):
    monkeypatch.setattr(config_module, "APP_DIR", tmp_path)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "fake")
    monkeypatch.setenv("MODEL_ID", "deepseek-v4-flash")
    monkeypatch.setenv(
        "ANTHROPIC_BASE_URL",
        "https://api.deepseek.com/anthropic",
    )
    monkeypatch.delenv("MODEL_SUPPORTS_VISION", raising=False)

    config = config_module.AgentConfig.from_env()

    assert config.vision_enabled is False
