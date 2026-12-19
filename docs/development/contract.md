# Q1 · 本组离线样例约定

这是内部草案，不代表上游已确认字段。四个 JSON 文件对应一次多跳问答，编号为区分大小写的字符串。

| 文件 | 提供什么 | 消费方 |
| --- | --- | --- |
| [chunks.json](../../examples/knowledge/chunks.json) | 同一父块下的子块编号和原文 | 评估集校验、证据回查 |
| [case.json](../../examples/evaluation/case.json) | 题目、标准答案、参考块 | 执行器和评分模块 |
| [response.json](../../examples/qa/response.json) | 一次模拟请求的有序排名、实际上下文、回答与引用 | 评分模块 |
| [expected.json](../../examples/evaluation/expected.json) | 手算结果和裁判状态 | 测试与界面原型 |

用 `case_id` 关联题目、响应和预期值，用 `index_version` 核对语料。此例取重排后的子块排名。真实数据需先确认阶段与粒度。引用不代替排名，排名也不代替模型实际收到的文本。

## F04 手算

参考块 A、B，前 3 位 B、C、B。先截断再去重，只有 B 命中。Recall@3 = 1/2，Precision@3 = 1/3。重复项不补位，短列表仍除以 k。

| 情况 | 统计规则 |
| --- | --- |
| 可答题明确返回空排名 | 两项都计 0 |
| 缺少排名数据 | 两项缺失，不计均值 |
| 预期无证据的拒答题显式给出空参考集 | 两项不适用，不计均值 |
| 缺少参考字段或可答题没有参考块 | 导入报错 |
| 本例裁判未运行 | 两项生成分数为 null，展示未评分 |

从仓库根目录执行 `pwsh -NoProfile -File ./scripts/check-examples.ps1`。该脚本只核验固定样例的一致性和两项手算值。
