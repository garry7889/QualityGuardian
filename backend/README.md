# 后端职责链

```text
datasets → runner → adapters/qa 或 adapters/mock → runner
                                                      ↓
experiments ← storage ← evaluation/retrieval 与 evaluation/judge
```

- `adapters/knowledge/` 提供原文、父子块和版本给 datasets 回查。datasets 校验题目并固定评估集版本。
- `runner/` 隔离会话、回放历史、关联请求。仅在最终结果完整后评分，失败重跑保留历史且汇总不重复。
- `adapters/qa/` 归一化真实问答记录，`adapters/mock/` 从 examples 读模拟记录。两者遵守同一内部语义。
- `evaluation/retrieval/` 计算检索指标。`evaluation/judge/` 判断忠实度和相关性，保留理由和证据定位。
- `storage/` 保存配置、原始记录和评分。`experiments/` 发起单变量运行，逐指标按共同有效题比较。
- `tests/unit/` 放独立规则测试，`tests/integration/` 放跨模块测试。先用[固定样例](../docs/development/contract.md)验证，真实服务另行配置。
