from __future__ import annotations

import difflib
import hashlib
import itertools
import json
import os
import shlex
import subprocess
import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .memory import MemoryStore
from .skills import SkillRegistry

ToolHandler = Callable[..., str]


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    input_schema: dict[str, Any]
    handler: ToolHandler

    def api_definition(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "description": self.description,
            "input_schema": self.input_schema,
        }


class ToolRegistry:
    IGNORED_DIRECTORIES = {
        ".git",
        ".hg",
        ".svn",
        ".venv",
        "venv",
        "node_modules",
        "__pycache__",
        "dist",
        "build",
        ".next",
        "target",
    }
    MAX_READ_BYTES = 5_000_000

    def __init__(
        self,
        *,
        workspace: Path,
        state_dir: Path,
        memories: MemoryStore,
        skills: SkillRegistry,
    ):
        self.workspace = workspace.resolve()
        self.state_dir = state_dir
        self.memories = memories
        self.skills = skills
        self._tools: dict[str, Tool] = {}
        self._register_defaults()

    def _safe_path(self, value: str) -> Path:
        path = (self.workspace / value).resolve()
        if not path.is_relative_to(self.workspace):
            raise ValueError(f"Path escapes workspace: {value}")
        return path

    @staticmethod
    def _safe_pattern(pattern: str) -> str:
        candidate = Path(pattern)
        if candidate.is_absolute() or ".." in candidate.parts:
            raise ValueError(f"Pattern escapes workspace: {pattern}")
        return pattern

    def _register(self, tool: Tool) -> None:
        self._tools[tool.name] = tool

    @property
    def definitions(self) -> list[dict[str, Any]]:
        return [tool.api_definition() for tool in self._tools.values()]

    def execute(self, name: str, arguments: dict[str, Any]) -> str:
        tool = self._tools.get(name)
        if not tool:
            return f"Error: unknown tool: {name}"
        try:
            return tool.handler(**arguments)
        except TypeError as exc:
            return f"Error: invalid arguments for {name}: {exc}"
        except Exception as exc:
            return f"Error: {exc}"

    def list_files(self, pattern: str = "**/*", limit: int = 200) -> str:
        pattern = self._safe_pattern(pattern)
        matches = self._rg_files(pattern)
        if matches is None:
            matches = []
            for path in sorted(self.workspace.glob(pattern)):
                relative = path.relative_to(self.workspace)
                if any(part in self.IGNORED_DIRECTORIES for part in relative.parts):
                    continue
                if path.is_file() and path.resolve().is_relative_to(self.workspace):
                    matches.append(str(relative))
                    if len(matches) >= limit:
                        break
        else:
            matches = matches[:limit]
        return "\n".join(matches) if matches else "(no files)"

    def _rg_files(self, pattern: str) -> list[str] | None:
        args = ["rg", "--files", "--hidden", "--glob", pattern]
        for directory in sorted(self.IGNORED_DIRECTORIES):
            args.extend(["--glob", f"!{directory}/**"])
        try:
            completed = subprocess.run(
                args,
                cwd=self.workspace,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=30,
                check=False,
            )
        except (FileNotFoundError, subprocess.TimeoutExpired):
            return None
        if completed.returncode not in (0, 1):
            return None
        return sorted(line for line in completed.stdout.splitlines() if line)

    def read_file(
        self,
        path: str,
        start_line: int = 1,
        limit: int = 500,
    ) -> str:
        file_path = self._safe_path(path)
        if start_line < 1 or limit < 1:
            return "Error: start_line and limit must be positive"
        if file_path.stat().st_size > self.MAX_READ_BYTES:
            return (
                f"Error: file is larger than {self.MAX_READ_BYTES} bytes; "
                "use search_text or a narrower tool"
            )
        with file_path.open(encoding="utf-8") as handle:
            selected = list(
                itertools.islice(
                    handle,
                    start_line - 1,
                    start_line - 1 + limit,
                )
            )
        selected = [line.rstrip("\r\n") for line in selected]
        return "\n".join(selected)

    @staticmethod
    def _sha256(path: Path) -> str:
        digest = hashlib.sha256()
        with path.open("rb") as handle:
            for chunk in iter(lambda: handle.read(64 * 1024), b""):
                digest.update(chunk)
        return digest.hexdigest()

    @staticmethod
    def _atomic_write(path: Path, content: str) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        descriptor, temporary_name = tempfile.mkstemp(
            dir=path.parent,
            prefix=f".{path.name}.",
            suffix=".tmp",
        )
        temporary = Path(temporary_name)
        try:
            with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
                handle.write(content)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temporary, path)
        finally:
            temporary.unlink(missing_ok=True)

    def file_info(self, path: str) -> str:
        file_path = self._safe_path(path)
        if not file_path.is_file():
            return f"Error: file not found: {path}"
        return json.dumps(
            {
                "path": path,
                "size": file_path.stat().st_size,
                "sha256": self._sha256(file_path),
            },
            ensure_ascii=False,
        )

    def write_file(
        self,
        path: str,
        content: str,
        expected_sha256: str | None = None,
    ) -> str:
        file_path = self._safe_path(path)
        if file_path.exists():
            if not file_path.is_file():
                return f"Error: not a regular file: {path}"
            if expected_sha256 is None:
                return (
                    f"Error: {path} already exists; use edit_file or provide "
                    "expected_sha256 from file_info"
                )
            actual_sha256 = self._sha256(file_path)
            if actual_sha256 != expected_sha256:
                return (
                    f"Error: {path} changed since inspection "
                    f"(expected {expected_sha256}, got {actual_sha256})"
                )
        self._atomic_write(file_path, content)
        return f"Wrote {len(content)} characters to {path}"

    def edit_file(self, path: str, old_text: str, new_text: str) -> str:
        file_path = self._safe_path(path)
        text = file_path.read_text(encoding="utf-8")
        count = text.count(old_text)
        if count == 0:
            return f"Error: old_text not found in {path}"
        if count > 1:
            return f"Error: old_text appears {count} times; provide more context"
        updated = text.replace(old_text, new_text, 1)
        self._atomic_write(file_path, updated)
        diff = "".join(
            difflib.unified_diff(
                text.splitlines(keepends=True),
                updated.splitlines(keepends=True),
                fromfile=f"a/{path}",
                tofile=f"b/{path}",
            )
        )
        return f"Edited {path}\n{diff[:20_000]}"

    def search_text(
        self,
        query: str,
        pattern: str = "**/*",
        limit: int = 100,
    ) -> str:
        pattern = self._safe_pattern(pattern)
        if not query:
            return "Error: query cannot be empty"
        args = [
            "rg",
            "-n",
            "--no-heading",
            "--color",
            "never",
            "-F",
            "--hidden",
            "--glob",
            pattern,
        ]
        for directory in sorted(self.IGNORED_DIRECTORIES):
            args.extend(["--glob", f"!{directory}/**"])
        args.extend(["--", query, "."])
        try:
            completed = subprocess.run(
                args,
                cwd=self.workspace,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=30,
                check=False,
            )
        except FileNotFoundError:
            return "Error: rg is required for search_text"
        except subprocess.TimeoutExpired:
            return "Error: search timed out"
        if completed.returncode == 1:
            return "(no matches)"
        if completed.returncode != 0:
            return f"Error: {completed.stderr.strip()}"
        results = completed.stdout.splitlines()[:limit]
        return "\n".join(results) if results else "(no matches)"

    def run_command(self, command: str, timeout: int = 60) -> str:
        parts = shlex.split(command)
        completed = subprocess.run(
            parts,
            cwd=self.workspace,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=min(max(timeout, 1), 120),
            shell=False,
        )
        output = (completed.stdout + completed.stderr).strip() or "(no output)"
        return f"exit_code={completed.returncode}\n{output[:50_000]}"

    def todo_write(self, todos: list[dict[str, str]]) -> str:
        allowed = {"pending", "in_progress", "completed"}
        for index, item in enumerate(todos):
            if not isinstance(item, dict) or not item.get("content"):
                return f"Error: todos[{index}] needs content"
            if item.get("status") not in allowed:
                return f"Error: todos[{index}] has invalid status"
        path = self.state_dir / "todos.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(todos, ensure_ascii=False, indent=2), encoding="utf-8")
        rendered = [
            f"[{'x' if item['status'] == 'completed' else ' '}] "
            f"{item['content']} ({item['status']})"
            for item in todos
        ]
        return "Current todos:\n" + "\n".join(rendered)

    def _register_defaults(self) -> None:
        def object_schema(
            properties: dict[str, Any],
            required: tuple[str, ...] = (),
        ) -> dict[str, Any]:
            return {
                "type": "object",
                "properties": properties,
                "required": list(required),
            }

        self._register(Tool(
            "list_files", "列出工作空间内匹配的文件。",
            object_schema({
                "pattern": {"type": "string", "default": "**/*"},
                "limit": {"type": "integer", "default": 200},
            }),
            self.list_files,
        ))
        self._register(Tool(
            "read_file", "读取工作空间内的文本文件。",
            object_schema({
                "path": {"type": "string"},
                "start_line": {"type": "integer", "default": 1},
                "limit": {"type": "integer", "default": 500},
            }, ("path",)),
            self.read_file,
        ))
        self._register(Tool(
            "file_info", "读取文件大小和 SHA-256，用于安全地完整覆盖文件。",
            object_schema({"path": {"type": "string"}}, ("path",)),
            self.file_info,
        ))
        self._register(Tool(
            "write_file", "创建文件；覆盖现有文件时必须提供 file_info 返回的 SHA-256。",
            object_schema({
                "path": {"type": "string"},
                "content": {"type": "string"},
                "expected_sha256": {"type": "string"},
            }, ("path", "content")),
            self.write_file,
        ))
        self._register(Tool(
            "edit_file", "精确替换文件中唯一出现的一段文本。",
            object_schema({
                "path": {"type": "string"},
                "old_text": {"type": "string"},
                "new_text": {"type": "string"},
            }, ("path", "old_text", "new_text")),
            self.edit_file,
        ))
        self._register(Tool(
            "search_text", "在工作空间文本文件中搜索字符串。",
            object_schema({
                "query": {"type": "string"},
                "pattern": {"type": "string", "default": "**/*"},
                "limit": {"type": "integer", "default": 100},
            }, ("query",)),
            self.search_text,
        ))
        self._register(Tool(
            "run_command", "在工作空间运行一个不含 shell 管道的命令；每次都需要用户确认。",
            object_schema({
                "command": {"type": "string"},
                "timeout": {"type": "integer", "default": 60},
            }, ("command",)),
            self.run_command,
        ))
        self._register(Tool(
            "todo_write", "创建或更新当前任务计划。",
            object_schema({
                "todos": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "content": {"type": "string"},
                            "status": {
                                "type": "string",
                                "enum": ["pending", "in_progress", "completed"],
                            },
                        },
                        "required": ["content", "status"],
                    },
                },
            }, ("todos",)),
            self.todo_write,
        ))
        self._register(Tool(
            "remember", "保存明确、非敏感且长期有效的用户偏好或事实。",
            object_schema({
                "content": {"type": "string"},
                "category": {
                    "type": "string",
                    "enum": ["preference", "profile", "project", "reference"],
                },
            }, ("content",)),
            self.memories.remember,
        ))
        self._register(Tool(
            "load_skill", "按名称加载一项技能的完整说明。",
            object_schema({"name": {"type": "string"}}, ("name",)),
            self.skills.load,
        ))
        self._register(Tool(
            "load_skill_resource", "读取某项技能目录中引用的文本资源。",
            object_schema({
                "name": {"type": "string"},
                "path": {"type": "string"},
            }, ("name", "path")),
            self.skills.load_resource,
        ))
