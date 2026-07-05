from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import yaml


@dataclass(frozen=True)
class Skill:
    name: str
    description: str
    content: str
    directory: Path


class SkillRegistry:
    def __init__(self, directory: Path):
        self.directory = directory
        self._skills: dict[str, Skill] = {}
        self.refresh()

    @staticmethod
    def _metadata(text: str) -> dict:
        if not text.startswith("---"):
            return {}
        parts = text.split("---", 2)
        if len(parts) < 3:
            return {}
        try:
            value = yaml.safe_load(parts[1])
        except yaml.YAMLError:
            return {}
        return value if isinstance(value, dict) else {}

    def refresh(self) -> None:
        self._skills = {}
        if not self.directory.exists():
            return
        for manifest in sorted(self.directory.rglob("SKILL.md")):
            if manifest.stat().st_size > 200_000:
                raise ValueError(f"Skill manifest is too large: {manifest}")
            text = manifest.read_text(encoding="utf-8")
            metadata = self._metadata(text)
            name = str(metadata.get("name") or manifest.parent.name)
            description = " ".join(
                str(metadata.get("description") or "No description").splitlines()
            )
            if name in self._skills:
                other = self._skills[name].directory / "SKILL.md"
                raise ValueError(
                    f"Duplicate skill name '{name}': {other} and {manifest}"
                )
            self._skills[name] = Skill(
                name,
                description.strip(),
                text,
                manifest.parent.resolve(),
            )

    def catalog(self) -> str:
        if not self._skills:
            return "(暂无可用技能)"
        return "\n".join(
            f"- {skill.name}: {skill.description}"
            for skill in self._skills.values()
        )

    def load(self, name: str) -> str:
        skill = self._skills.get(name)
        return skill.content if skill else f"Error: skill not found: {name}"

    def load_resource(self, name: str, path: str) -> str:
        skill = self._skills.get(name)
        if not skill:
            return f"Error: skill not found: {name}"
        resource = (skill.directory / path).resolve()
        if not resource.is_relative_to(skill.directory):
            return "Error: resource path escapes skill directory"
        if not resource.is_file():
            return f"Error: skill resource not found: {path}"
        if resource.stat().st_size > 200_000:
            return "Error: skill resource is too large"
        try:
            return resource.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            return "Error: skill resource is not a UTF-8 text file"

    def bootstrap(self) -> str:
        skill = self._skills.get("superpowers:using-superpowers")
        return skill.content if skill else ""
