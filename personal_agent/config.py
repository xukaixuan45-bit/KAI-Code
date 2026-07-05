from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

APP_DIR = Path(__file__).resolve().parent.parent


@dataclass(frozen=True)
class AgentConfig:
    """Runtime configuration loaded from environment variables."""

    app_dir: Path
    workspace: Path
    state_dir: Path
    skills_dir: Path
    model_id: str
    api_key: str
    base_url: str | None
    max_tokens: int = 8_000
    max_tool_rounds: int = 30
    context_char_limit: int = 80_000
    vision_enabled: bool = True
    profile: str = "code"
    max_api_retries: int = 2
    retry_base_delay: float = 0.25

    @classmethod
    def from_env(cls) -> AgentConfig:
        # Agent-local values win; the repository .env remains a convenient fallback.
        load_dotenv(APP_DIR.parent / ".env", override=False)
        load_dotenv(APP_DIR / ".env", override=True)

        workspace_value = os.getenv("AGENT_WORKSPACE", "workspace")
        workspace = Path(workspace_value).expanduser()
        if not workspace.is_absolute():
            workspace = APP_DIR / workspace

        state_value = os.getenv("AGENT_STATE_DIR", ".agent_state")
        state_dir = Path(state_value).expanduser()
        if not state_dir.is_absolute():
            state_dir = APP_DIR / state_dir

        base_url = os.getenv("ANTHROPIC_BASE_URL") or None
        vision_value = os.getenv("MODEL_SUPPORTS_VISION")
        if vision_value is None:
            vision_enabled = not (
                base_url and "api.deepseek.com" in base_url.lower()
            )
        else:
            vision_enabled = vision_value.strip().lower() in {"1", "true", "yes", "on"}
        profile = os.getenv("AGENT_PROFILE", "code").strip().lower()

        return cls(
            app_dir=APP_DIR,
            workspace=workspace.resolve(),
            state_dir=state_dir.resolve(),
            skills_dir=(APP_DIR / "skills").resolve(),
            model_id=os.getenv("MODEL_ID", ""),
            api_key=os.getenv("ANTHROPIC_API_KEY", ""),
            base_url=base_url,
            max_tokens=int(os.getenv("AGENT_MAX_TOKENS", "8000")),
            max_tool_rounds=int(os.getenv("AGENT_MAX_TOOL_ROUNDS", "30")),
            context_char_limit=int(os.getenv("AGENT_CONTEXT_CHAR_LIMIT", "80000")),
            vision_enabled=vision_enabled,
            profile=profile,
            max_api_retries=int(os.getenv("AGENT_MAX_API_RETRIES", "2")),
            retry_base_delay=float(os.getenv("AGENT_RETRY_BASE_DELAY", "0.25")),
        )

    def validate(self) -> None:
        missing = []
        if not self.api_key:
            missing.append("ANTHROPIC_API_KEY")
        if not self.model_id:
            missing.append("MODEL_ID")
        if missing:
            names = ", ".join(missing)
            raise ValueError(f"缺少配置：{names}。请复制 .env.example 为 .env 后填写。")
        if self.profile not in {"code", "desktop", "hybrid"}:
            raise ValueError("AGENT_PROFILE 必须是 code、desktop 或 hybrid")
        if self.max_api_retries < 0:
            raise ValueError("AGENT_MAX_API_RETRIES 不能小于 0")
        if self.retry_base_delay < 0:
            raise ValueError("AGENT_RETRY_BASE_DELAY 不能小于 0")

    def prepare_directories(self) -> None:
        self.workspace.mkdir(parents=True, exist_ok=True)
        self.state_dir.mkdir(parents=True, exist_ok=True)
        self.skills_dir.mkdir(parents=True, exist_ok=True)
