from __future__ import annotations

from scripts.configure_env import (
    DEFAULT_BASE_URL,
    prepare_env_text,
    read_env_value,
    upsert_env_value,
)


def test_prepare_env_text_completes_deepseek_configuration():
    configured = prepare_env_text("MODEL_ID=deepseek-v4-flash\n", "secret-key")

    assert read_env_value(configured, "ANTHROPIC_API_KEY") == "secret-key"
    assert read_env_value(configured, "ANTHROPIC_BASE_URL") == DEFAULT_BASE_URL
    assert read_env_value(configured, "AGENT_WORKSPACE") == "workspace"
    assert read_env_value(configured, "AGENT_PROFILE") == "code"


def test_prepare_env_text_preserves_non_deepseek_provider():
    original = (
        "MODEL_ID=claude-example\n"
        "ANTHROPIC_BASE_URL=https://provider.example/v1\n"
        "AGENT_WORKSPACE=/tmp/my-project\n"
    )

    configured = prepare_env_text(original, "new-key")

    assert read_env_value(configured, "ANTHROPIC_BASE_URL") == (
        "https://provider.example/v1"
    )
    assert read_env_value(configured, "AGENT_WORKSPACE") == "/tmp/my-project"


def test_upsert_env_value_quotes_special_characters():
    configured = upsert_env_value("", "ANTHROPIC_API_KEY", 'key#"with\\chars')

    assert configured == 'ANTHROPIC_API_KEY="key#\\"with\\\\chars"\n'
