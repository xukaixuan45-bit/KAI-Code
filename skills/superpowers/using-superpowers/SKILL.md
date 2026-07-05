---
name: superpowers:using-superpowers
description: 在每次任务开始时使用，负责发现并加载适用的 Superpowers 流程技能。
---

# Using Superpowers

开始回答、提问、浏览代码或执行工具之前，先检查技能目录。

## 强制规则

1. 只要某项技能有合理可能适用，就先调用 `load_skill`。
2. 流程技能优先于实现动作：
   - 新功能或方案不清楚：`superpowers:brainstorming`
   - 已确认方案、需要拆解：`superpowers:writing-plans`
   - 按既有计划开发：`superpowers:executing-plans`
   - 功能或修复实现：`superpowers:test-driven-development`
   - Bug、失败或异常：`superpowers:systematic-debugging`
   - 准备声称完成：`superpowers:verification-before-completion`
   - 收到审查意见：`superpowers:receiving-code-review`
   - 请求或执行审查：`superpowers:requesting-code-review`
3. 技能正文引用同目录文件时，用 `load_skill_resource` 读取。
4. 技能含检查清单时，用 `todo_write` 跟踪，不能只在脑中记。
5. 用户当前指令高于技能；发生冲突时指出冲突并服从用户。
6. 不要一次加载全部技能。按当前阶段加载最小必要集合。

加载技能后，简短说明正在使用哪个技能及用途，然后严格执行。
