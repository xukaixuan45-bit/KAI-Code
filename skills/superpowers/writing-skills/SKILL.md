---
name: superpowers:writing-skills
description: 创建或修改 Agent Skill 时使用，确保触发准确、内容可执行并经过行为验证。
---

# Writing Skills

Skill 是给 Agent 执行的操作规程，不是面向人类的长篇教程。

## 结构

每个 Skill 放在独立目录：

```text
skill-name/
├── SKILL.md
├── reference.md
└── scripts/
```

`SKILL.md` 必须包含 YAML frontmatter：

```yaml
---
name: namespace:skill-name
description: 说明什么条件下应该使用，而不是罗列全部步骤
---
```

## 原则

- 描述负责触发，正文负责执行。
- 指令使用祈使句，步骤具有可观察结果。
- 关键安全和验证规则放在正文，不埋在引用文件。
- 大型参考资料按需拆出，通过 `load_skill_resource` 加载。
- 不引用当前 Harness 不存在的工具。
- 清楚写出停止条件、失败处理和用户确认点。

## 验证

至少设计三类行为场景：

1. 应该触发并正确执行。
2. 不应该触发。
3. 有压力或工具失败时仍遵守关键约束。

修改后刷新技能目录或重启 Agent，再通过真实对话验证；仅确认文件能加载不算完成。
