from __future__ import annotations

import base64
import re
import subprocess
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

ToolContent = str | list[dict[str, Any]]
ComputerToolHandler = Callable[..., ToolContent]


@dataclass(frozen=True)
class ComputerTool:
    name: str
    description: str
    schema: dict[str, Any]
    handler: ComputerToolHandler

    def api_definition(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "description": self.description,
            "input_schema": self.schema,
        }


class MacComputerTools:
    """Atomic macOS observation and control tools."""

    KEY_CODES = {
        "return": 36,
        "enter": 36,
        "tab": 48,
        "space": 49,
        "delete": 51,
        "escape": 53,
        "left": 123,
        "right": 124,
        "down": 125,
        "up": 126,
    }
    MODIFIERS = {
        "command": "command down",
        "shift": "shift down",
        "option": "option down",
        "control": "control down",
    }

    def __init__(self, state_dir: Path, *, vision_enabled: bool = True):
        self.state_dir = state_dir
        self.vision_enabled = vision_enabled
        self._tools: dict[str, ComputerTool] = {}
        self._x_scale = 1.0
        self._y_scale = 1.0
        self._has_observed = False
        self._register_defaults()

    @property
    def definitions(self) -> list[dict[str, Any]]:
        return [tool.api_definition() for tool in self._tools.values()]

    def execute(self, name: str, arguments: dict[str, Any]) -> ToolContent:
        tool = self._tools.get(name)
        if not tool:
            return f"Error: unknown computer tool: {name}"
        try:
            return tool.handler(**arguments)
        except subprocess.TimeoutExpired:
            return "Error: operation timed out"
        except TypeError as exc:
            return f"Error: invalid arguments: {exc}"
        except Exception as exc:
            return f"Error: {exc}"

    @staticmethod
    def _run(args: list[str], *, input_text: str | None = None) -> str:
        completed = subprocess.run(
            args,
            input=input_text,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=30,
            check=False,
        )
        output = (completed.stdout + completed.stderr).strip()
        if completed.returncode != 0:
            raise RuntimeError(output or f"command exited {completed.returncode}")
        return output

    def observe_screen(self) -> ToolContent:
        self.state_dir.mkdir(parents=True, exist_ok=True)
        screenshot = self.state_dir / "latest-screen.jpg"
        self._run([
            "/usr/sbin/screencapture",
            "-x",
            "-m",
            "-t",
            "jpg",
            str(screenshot),
        ])
        self._run(["/usr/bin/sips", "-Z", "1600", str(screenshot)])
        pixel_width, pixel_height = self._image_size(screenshot)
        logical_width, logical_height = self._logical_screen_size()
        if pixel_width and pixel_height and logical_width and logical_height:
            self._x_scale = logical_width / pixel_width
            self._y_scale = logical_height / pixel_height
        self._has_observed = True
        encoded = base64.b64encode(screenshot.read_bytes()).decode("ascii")
        return [
            {
                "type": "text",
                "text": (
                    f"Mac 主屏幕截图，图像尺寸 {pixel_width}x{pixel_height}。"
                    "click_at 使用图中像素坐标，工具会自动换算为系统坐标。"
                ),
            },
            {
                "type": "image",
                "source": {
                    "type": "base64",
                    "media_type": "image/jpeg",
                    "data": encoded,
                },
            },
        ]

    def _image_size(self, path: Path) -> tuple[int, int]:
        output = self._run([
            "/usr/bin/sips",
            "-g",
            "pixelWidth",
            "-g",
            "pixelHeight",
            str(path),
        ])
        width = re.search(r"pixelWidth:\s*(\d+)", output)
        height = re.search(r"pixelHeight:\s*(\d+)", output)
        return (
            int(width.group(1)) if width else 0,
            int(height.group(1)) if height else 0,
        )

    def _logical_screen_size(self) -> tuple[int, int]:
        script = 'tell application "Finder" to get bounds of window of desktop'
        try:
            output = self._run(["/usr/bin/osascript", "-e", script])
            values = [int(value.strip()) for value in output.split(",")]
            if len(values) == 4:
                return values[2] - values[0], values[3] - values[1]
        except (RuntimeError, ValueError):
            pass
        return 0, 0

    def get_active_app(self) -> str:
        script = (
            'tell application "System Events" to get name of first '
            "application process whose frontmost is true"
        )
        return self._run(["/usr/bin/osascript", "-e", script])

    def open_application(self, name: str) -> str:
        if not name.strip() or len(name) > 100:
            return "Error: invalid application name"
        self._run(["/usr/bin/open", "-a", name])
        return f"Opened application: {name}"

    def open_url(self, url: str) -> str:
        parsed = urlparse(url)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            return "Error: only valid http/https URLs are allowed"
        self._run(["/usr/bin/open", url])
        return f"Opened URL: {url}"

    def click_at(self, x: int, y: int, button: str = "left") -> str:
        if not self._has_observed:
            return "Error: call observe_screen before click_at"
        if button != "left":
            return "Error: only left click is supported"
        logical_x = round(x * self._x_scale)
        logical_y = round(y * self._y_scale)
        if logical_x < 0 or logical_y < 0:
            return "Error: coordinates must be non-negative"
        script = (
            "on run argv\n"
            'tell application "System Events" to click at '
            "{(item 1 of argv) as integer, (item 2 of argv) as integer}\n"
            "end run"
        )
        self._run(
            ["/usr/bin/osascript", "-", str(logical_x), str(logical_y)],
            input_text=script,
        )
        return f"Clicked screenshot ({x}, {y}) -> macOS ({logical_x}, {logical_y})"

    def type_text(self, text: str) -> str:
        if not text:
            return "Error: text cannot be empty"
        script = (
            "on run argv\n"
            'tell application "System Events" to keystroke item 1 of argv\n'
            "end run"
        )
        self._run(["/usr/bin/osascript", "-", text], input_text=script)
        return f"Typed {len(text)} characters"

    def press_key(self, key: str, modifiers: list[str] | None = None) -> str:
        key = key.lower()
        modifiers = modifiers or []
        invalid = [item for item in modifiers if item not in self.MODIFIERS]
        if invalid:
            return f"Error: invalid modifiers: {invalid}"
        using = ""
        if modifiers:
            using = " using {" + ", ".join(self.MODIFIERS[item] for item in modifiers) + "}"
        if key in self.KEY_CODES:
            action = f"key code {self.KEY_CODES[key]}{using}"
            args = ["/usr/bin/osascript", "-"]
        elif len(key) == 1:
            action = f"keystroke item 1 of argv{using}"
            args = ["/usr/bin/osascript", "-", key]
        else:
            return f"Error: unsupported key: {key}"
        script = f'on run argv\ntell application "System Events" to {action}\nend run'
        self._run(args, input_text=script)
        return f"Pressed key: {key} with {modifiers}"

    def _register(self, tool: ComputerTool) -> None:
        self._tools[tool.name] = tool

    def _register_defaults(self) -> None:
        def schema(properties: dict, required: tuple[str, ...] = ()) -> dict:
            return {
                "type": "object",
                "properties": properties,
                "required": list(required),
            }

        if self.vision_enabled:
            self._register(ComputerTool(
                "observe_screen",
                "截取并查看当前 Mac 主屏幕。点击前和重要操作后应先观察屏幕。",
                schema({}),
                self.observe_screen,
            ))
        self._register(ComputerTool(
            "get_active_app",
            "读取当前位于最前方的应用名称。",
            schema({}),
            self.get_active_app,
        ))
        self._register(ComputerTool(
            "open_application",
            "按应用名称打开 macOS 应用。",
            schema({"name": {"type": "string"}}, ("name",)),
            self.open_application,
        ))
        self._register(ComputerTool(
            "open_url",
            "使用默认浏览器打开 http/https 网页。",
            schema({"url": {"type": "string"}}, ("url",)),
            self.open_url,
        ))
        if self.vision_enabled:
            self._register(ComputerTool(
                "click_at",
                "点击最近一次主屏幕截图中的像素坐标。必须先 observe_screen。",
                schema({
                    "x": {"type": "integer"},
                    "y": {"type": "integer"},
                    "button": {"type": "string", "enum": ["left"]},
                }, ("x", "y")),
                self.click_at,
            ))
        self._register(ComputerTool(
            "type_text",
            "向当前聚焦的输入框键入普通文本。禁止用于密码或秘密。",
            schema({"text": {"type": "string"}}, ("text",)),
            self.type_text,
        ))
        self._register(ComputerTool(
            "press_key",
            "发送单键或带 command/shift/option/control 的快捷键。",
            schema({
                "key": {"type": "string"},
                "modifiers": {
                    "type": "array",
                    "items": {
                        "type": "string",
                        "enum": ["command", "shift", "option", "control"],
                    },
                },
            }, ("key",)),
            self.press_key,
        ))
