---
name: superpowers:requesting-code-review
description: 功能完成或交付前使用，在没有子 Agent 时执行结构化自审并生成审查摘要。
---

# Requesting Code Review

当前 Harness 没有独立审查子 Agent，因此执行结构化自审；不要把自审冒充独立评审。

## 自审步骤

1. 读取用户要求、设计和计划。
2. 查看完整 diff，不只看最后修改的文件。
3. 按严重性检查：
   - 安全漏洞和权限越界
   - 错误行为、边界条件、数据丢失
   - API/格式兼容性
   - 测试缺口
   - 不必要复杂度和可维护性
4. 对可疑点运行针对性测试或静态检查。
5. 输出：
   - Critical / Important / Minor 问题
   - 每项文件位置和证据
   - 没有发现问题时明确说明审查范围和残余风险

审查结束仍需加载 `superpowers:verification-before-completion`。
