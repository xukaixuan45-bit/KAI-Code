---
name: superpowers:test-driven-development
description: 实现任何新行为、Bug 修复或重构时使用，坚持 RED-GREEN-REFACTOR。
---

# Test-Driven Development

## 核心规则

没有先观察到正确失败的测试，就不写对应生产代码。

## RED

1. 写一个最小测试，只描述一个可观察行为。
2. 运行最小范围测试。
3. 确认它是断言失败，而不是导入、语法或测试环境错误。
4. 确认失败原因正是功能尚未实现。

如果测试立即通过，说明它没有覆盖新行为，修正测试。

## GREEN

1. 写刚好足以让测试通过的实现。
2. 不提前增加配置、抽象或未来功能。
3. 重新运行该测试，再运行相关测试。
4. 修实现，不为迎合错误实现而修改测试。

## REFACTOR

只有全部为绿时才能：

- 消除重复
- 改善命名
- 提取清晰的小接口

重构后再次运行测试。

## 例外

生成文件、一次性探索、纯文档或用户明确要求跳过时，可以说明原因并请求同意。不要自行假定例外。

涉及大量 Mock 或测试专用生产接口时，先读取：
`load_skill_resource(name="superpowers:test-driven-development", path="testing-anti-patterns.md")`
