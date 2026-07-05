#!/bin/bash

set -u

APP_DIR="$(cd "$(dirname "$0")" && pwd)"
VENV_DIR="$APP_DIR/.venv"
STAMP_FILE="$VENV_DIR/.kai-code-dependencies"

pause_after_error() {
    local exit_code="$1"
    echo
    echo "启动失败（错误码：${exit_code}）。"
    echo "请根据上方提示处理后重试。"
    read -r -p "按回车键关闭窗口……" _
    exit "$exit_code"
}

find_python() {
    local candidate
    for candidate in python3.13 python3.12 python3.11 python3; do
        if command -v "$candidate" >/dev/null 2>&1 &&
            "$candidate" -c 'import sys; raise SystemExit(sys.version_info < (3, 11))' \
                >/dev/null 2>&1; then
            command -v "$candidate"
            return 0
        fi
    done
    return 1
}

clear
echo "========================================"
echo "          KAI Code 一键启动器"
echo "========================================"
echo

SYSTEM_PYTHON="$(find_python)" || {
    echo "未找到 Python 3.11 或更高版本。"
    echo "请先从 https://www.python.org/downloads/ 安装 Python，然后重新双击启动。"
    pause_after_error 1
}

cd "$APP_DIR" || pause_after_error 1

if [ ! -x "$VENV_DIR/bin/python" ]; then
    echo "[1/3] 正在创建独立运行环境……"
    "$SYSTEM_PYTHON" -m venv "$VENV_DIR" || pause_after_error $?
else
    echo "[1/3] 独立运行环境已就绪。"
fi

VENV_PYTHON="$VENV_DIR/bin/python"
PROJECT_HASH="$("$SYSTEM_PYTHON" -c \
    'import hashlib, pathlib; print(hashlib.sha256(pathlib.Path("pyproject.toml").read_bytes()).hexdigest())')" \
    || pause_after_error $?
INSTALLED_HASH=""
if [ -f "$STAMP_FILE" ]; then
    INSTALLED_HASH="$(tr -d '[:space:]' < "$STAMP_FILE")"
fi

if [ "$PROJECT_HASH" != "$INSTALLED_HASH" ] ||
    ! "$VENV_PYTHON" -c 'import anthropic, dotenv, yaml' >/dev/null 2>&1; then
    echo "[2/3] 正在安装 KAI Code 及所需依赖，首次运行可能需要几分钟……"
    "$VENV_PYTHON" -m pip install --disable-pip-version-check -e "$APP_DIR" ||
        pause_after_error $?
    printf '%s\n' "$PROJECT_HASH" > "$STAMP_FILE" || pause_after_error $?
else
    echo "[2/3] 所需依赖已安装。"
fi

echo "[3/3] 正在检查运行配置……"
"$VENV_PYTHON" "$APP_DIR/scripts/configure_env.py" || pause_after_error $?

echo
echo "配置完成，正在启动……"
echo
"$VENV_PYTHON" "$APP_DIR/main.py"
EXIT_CODE=$?

if [ "$EXIT_CODE" -ne 0 ]; then
    pause_after_error "$EXIT_CODE"
fi

echo
read -r -p "KAI Code 已退出，按回车键关闭窗口……" _ || true
exit 0
