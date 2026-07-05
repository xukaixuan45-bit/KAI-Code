# KAI Code

> 一个安全优先、可扩展、面向个人开发者的终端编程 Agent。

![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB)
![License](https://img.shields.io/badge/License-MIT-green)
![Status](https://img.shields.io/badge/Status-Alpha-orange)

KAI Code 将模型、代码工具、长期记忆、Skills 和可选的 macOS 控制能力放进同一个
Agent Loop。它可以阅读和修改项目、搜索代码、执行经过确认的命令，并按照
Superpowers 工作流完成需求分析、测试驱动开发、系统调试和交付验证。

项目目前处于 Alpha 阶段，适合个人学习、实验和受监督的本地开发，不建议在无人值守
或生产环境中运行。

## 功能

- **编程 Agent**：读取、搜索、创建和精确编辑代码文件
- **安全执行**：命令逐次确认，拒绝危险 Git 操作、Shell 包装器和内联脚本
- **工作区隔离**：文件工具只能访问 `AGENT_WORKSPACE`
- **任务规划**：使用 Todo 跟踪复杂任务的执行进度
- **长期记忆**：在本地保存用户明确要求记住的偏好
- **Skills 系统**：按需加载技能，避免一次性塞入全部上下文
- **Superpowers Core**：内置需求澄清、计划、TDD、调试、评审与验证流程
- **上下文压缩**：长对话自动总结，保留目标、决策和未完成事项
- **macOS 助手**：可选的应用打开、快捷键、输入、截图观察和坐标点击
- **DeepSeek 支持**：通过 Anthropic 兼容接口接入 DeepSeek 模型

## 工作原理

```text
用户输入
   ↓
动态 System Prompt（工作区 + Skills + 相关记忆）
   ↓
模型决策 ──→ 直接回答
   │
   └──────→ 工具调用 → 权限检查 → 执行 → 结果回传
                         ↑                    │
                         └──── Agent Loop ────┘
```

## 快速开始

### macOS 一键启动（推荐）

1. 获取项目并打开项目文件夹。
2. 双击 **`启动 KAI Code.command`**。
3. 首次启动时，根据提示输入 DeepSeek API Key。

启动器会自动检查 Python 版本、创建 `.venv`、安装依赖、生成本机 `.env` 配置，然后
直接启动 KAI Code。API Key 输入时不会显示，只保存在项目目录的 `.env` 文件中。
之后再次双击会跳过已经完成的步骤，直接进入欢迎界面。

系统要求 Python 3.11 或更高版本，首次安装依赖时需要连接网络。如果 macOS 首次阻止
打开下载的 `.command` 文件，请右键点击该文件并选择“打开”。

默认配置使用 DeepSeek `deepseek-v4-flash`，工作空间为项目内的 `workspace/`。如需更换
模型服务、模型或工作目录，可以退出后编辑 `.env`，再重新双击启动。

### 手动安装

#### 1. 获取项目

```bash
git clone https://github.com/xukaixuan45-bit/KAI-Code.git
cd KAI-Code
```

#### 2. 创建环境并安装

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e .
```

Windows PowerShell 使用：

```powershell
.venv\Scripts\Activate.ps1
python -m pip install -e .
```

#### 3. 配置模型

```bash
cp .env.example .env
```

编辑 `.env`。DeepSeek 示例：

```env
ANTHROPIC_API_KEY=你的_DeepSeek_API_Key
ANTHROPIC_BASE_URL=https://api.deepseek.com/anthropic
MODEL_ID=deepseek-v4-flash
AGENT_WORKSPACE=/你的代码仓库绝对路径
AGENT_PROFILE=code
```

虽然变量名为 `ANTHROPIC_API_KEY`，这里填写的是 DeepSeek API Key；这是因为项目通过
Anthropic 兼容协议调用模型。请勿把真实密钥写进 `.env.example`、提交到 Git，或发送
到聊天和 Issue 中。

其他兼容 Anthropic Messages API 的服务也可以通过 `ANTHROPIC_BASE_URL` 接入。

#### 4. 启动

```bash
kai-code
```

也可以直接运行：

```bash
python main.py
```

## 使用示例

```text
请先阅读这个项目的结构，告诉我登录模块是如何工作的。

为用户接口增加邮箱格式校验，先写测试，再实现并运行测试。

定位这次测试失败的根因，暂时不要修改代码。

记住：这个项目新增 Python 代码时必须补充类型标注。
```

交互命令：

| 命令 | 作用 |
| --- | --- |
| `/help` | 查看帮助 |
| `/clear` | 清空当前对话，保留长期记忆 |
| `/todos` | 查看任务计划 |
| `/memories` | 查看长期记忆 |
| `/quit` | 退出 |

## 运行模式

通过 `.env` 中的 `AGENT_PROFILE` 选择工具范围：

| 模式 | 能力 | 推荐场景 |
| --- | --- | --- |
| `code` | 编程、文件、命令、记忆和 Skills | 日常编程，默认推荐 |
| `desktop` | 编程能力 + macOS 控制 | 需要操作桌面应用 |
| `hybrid` | 当前等同于完整能力，为扩展保留 | 实验性组合工作流 |

DeepSeek 当前不支持图片输入。检测到 DeepSeek 地址时，KAI Code 会自动隐藏截图理解和
坐标点击工具，其他编程及桌面能力不受影响。

## 安全设计

KAI Code 会执行本地操作，请始终审阅模型提出的动作。

- 文件读写被限制在配置的工作区内
- 修改已有文件前使用 SHA-256 或精确旧文本防止覆盖并发变更
- 写文件采用同目录临时文件和原子替换
- 外部命令、点击、输入和快捷键默认拒绝，只有明确输入 `y` 才会执行
- 禁止破坏性 Git 命令、Shell 包装器、内联解释器代码和本地 `file://` URL
- 记忆模块拒绝保存疑似密码、Token 和 API Key 的内容
- API 临时错误会退避重试，最终失败时回滚当前对话轮次

使用 `desktop` 或 `hybrid` 模式时，屏幕截图可能被发送到你配置的模型服务。屏幕中
包含密码、验证码、密钥、支付或隐私信息时，请勿使用屏幕观察功能。

## macOS 电脑控制

电脑控制目前仅针对 macOS 主屏幕实现。第一次使用时，系统可能要求为启动 KAI Code
的终端或 IDE 授予以下权限：

- 屏幕录制：截图和视觉理解
- 辅助功能：点击、输入和快捷键
- 自动化：控制 System Events、Finder 等应用

请在“系统设置 → 隐私与安全性”中管理权限。多显示器、拖拽、滚动和浏览器 DOM 控制
暂未实现。

## Skills 与 Superpowers

在 `skills/<skill-name>/SKILL.md` 中可以添加个人技能：

```markdown
---
name: my-skill
description: 一句话说明什么时候使用
---

# My Skill

这里写工作方法、规则和检查清单。
```

内置的 Superpowers Core 包含需求澄清、计划编写与执行、测试驱动开发、系统调试、
代码评审和完成前验证等技能。它基于 Superpowers v6.1.1 适配；上游信息和许可证见
[`skills/superpowers/UPSTREAM.md`](skills/superpowers/UPSTREAM.md)。

当前版本尚未实现隔离 Subagent 与 Git worktree 生命周期，因此没有启用依赖这些能力
的并行开发流程。

## 项目结构

```text
KAI-Code/
├── 启动 KAI Code.command       # macOS 双击安装与启动入口
├── main.py                    # CLI 入口与欢迎信息
├── scripts/
│   └── configure_env.py       # 首次启动配置向导
├── personal_agent/
│   ├── loop.py                # Agent Loop
│   ├── model.py               # 模型适配层
│   ├── tools.py               # 编程工具
│   ├── computer.py            # macOS 控制工具
│   ├── permissions.py         # 权限决策
│   ├── skills.py              # Skills 加载
│   ├── memory.py              # 本地长期记忆
│   ├── prompts.py             # 动态 System Prompt
│   ├── context.py             # 上下文压缩
│   └── hooks.py               # 生命周期扩展点
├── skills/                    # 内置和个人技能
├── tests/                     # 不调用真实模型 API 的测试
├── workspace/                 # 默认隔离工作区
├── .env.example               # 配置模板
└── pyproject.toml             # 包与开发工具配置
```

运行数据保存在 `.agent_state/`，默认工作文件保存在 `workspace/`。两者的用户内容都不会
提交到 Git。

## 本地开发

```bash
python -m pip install -e ".[dev]"
ruff check .
mypy personal_agent
pytest
```

测试使用模拟模型，不会消耗真实 API 额度。

## 路线图

- 流式输出与更友好的终端界面
- 可恢复的会话历史
- 隔离 Subagent 与 worktree 工作流
- 更细粒度的权限策略和操作审计
- 更多模型供应商与跨平台桌面能力

## 参与贡献

欢迎提交 Issue 和 Pull Request。建议在提交前运行完整的静态检查和测试，并避免在日志、
截图、测试夹具或提交历史中包含任何密钥和私人数据。

## License

KAI Code 使用 [MIT License](LICENSE)。`skills/superpowers/` 中的适配内容保留其上游
MIT 许可证及署名。
