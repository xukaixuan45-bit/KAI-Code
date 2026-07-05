---
name: superpowers:executing-plans
description: 用户已批准实现计划，需要按步骤执行并提供检查点时使用。
---

# Executing Plans

## 开始前

1. 读取完整计划并检查是否有遗漏、矛盾或危险假设。
2. 有实质问题先报告，不能盲目执行。
3. 使用 `todo_write` 建立任务列表，同时只保留一个 `in_progress`。
4. 加载 `superpowers:test-driven-development`。

## 执行

- 严格按计划顺序工作；发现计划失效时暂停并说明。
- 每个行为先写测试并确认正确失败，再写最小实现。
- 每完成一项立即运行指定验证，更新 Todo。
- 不顺手修改范围外代码。
- 工具失败要读取真实输出，不重复碰运气。
- 默认每完成 2～3 个任务给出一次简短检查点。

## 完成

所有任务结束后加载 `superpowers:verification-before-completion`。
只有新鲜验证证据支持时，才能声称完成。
