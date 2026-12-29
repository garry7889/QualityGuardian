# Q1 · 本组离线样例约定

这是内部草案，不代表上游已确认字段。四个 JSON 文件对应一次多跳问答，编号为区分大小写的字符串。

| 文件 | 提供什么 | 消费方 |
| --- | --- | --- |
| [chunks.json](../../examples/knowledge/chunks.json) | 同一父块下的子块编号和原文 | 评估集校验、证据回查 |
| [case.json](../../examples/evaluation/case.json) | 题目、标准答案、参考块 | 执行器和评分模块 |
| [response.json](../../examples/qa/response.json) | 一次模拟请求的有序排名、实际上下文、回答与引用 | 评分模块 |
| [expected.json](../../examples/evaluation/expected.json) | 手算结果和裁判状态 | 测试与界面原型 |

用 `case_id` 关联题目、响应和预期值，用 `index_version` 核对语料。题号区分大小写，允许 `Q1` 与 `q1` 并存，拒绝单独的 `.` 和 `..`。每次运行固定一个 `ranking_stage`，样例默认取重排后的子块排名 `post_rerank`。真实数据需先确认阶段与粒度。引用不代替排名，排名也不代替模型实际收到的文本。

## F04 手算

参考块 A、B，前 3 位 B、C、B。先截断再去重，只有 B 命中。Recall@3 = 1/2，Precision@3 = 1/3。重复项不补位，短列表仍除以 k。

| 情况 | 统计规则 |
| --- | --- |
| 可答题明确返回空排名 | 两项都计 0 |
| 缺少排名数据 | 两项缺失，不计均值 |
| 预期无证据的拒答题显式给出空参考集 | 两项不适用，不计均值 |
| 缺少参考字段、可答题没有参考块或 refusal 带有非空参考 | 导入报错，默认阻止发布 |
| 响应索引版本或排名阶段不符 | 原始响应留在单题明细。检索记 failed，不计均值 |
| 本例裁判未运行，包括问答执行失败时 | 两项生成分数为 null，状态 not_run，展示未评分 |

例如复制 Q1 为 Q2，改用新的请求号并令排名为 `["A","B"]`。若 Q2 阶段为 `pre_rerank`，默认批次只计 Q1，召回率均值为 0.5。两题都是 `post_rerank` 时计 2 题，召回率均值为 0.75。

从仓库根目录执行 `pwsh -NoProfile -File ./scripts/check-examples.ps1`。该脚本只核验固定样例的一致性和两项手算值。

## 看板数据约定

前端 HTTP 模式先请求 `GET /api/v1/evaluation/batches`，从 `items` 选取已结束批次。再请求 `GET /api/v1/evaluation/batches/{batch_id}`，汇总与逐题页使用同一份数据。前端按题号查找对应的 `cases[]` 元素。运行进度、单题原始记录和复算继续使用[后端运行接口](../../backend/README.md#前后端约定)。

需要按题加载时，`GET /runs` 的 `items` 同时包含 running 和 completed 批次。选定 run_id 后，`GET /runs/{run_id}` 返回汇总和题号。用 `GET /runs/{run_id}/cases/{case_id}` 读取单题，`evidence[chunk_id]` 包含 id、text、source、parent_id、index_version 及可选行号 line。两条取数路径共用评分和分块快照。

| 看板字段 | 后端来源与含义 |
| --- | --- |
| batch_id、dataset_version | 分别对应 run_id、dataset_version_id。列表与批次详情共用 title、created_at、index_version、ranking_stage、k 和 case_count |
| cases[].case | 已发布的题目快照。scenario 中的 refusal 表示预期无证据拒答，独立于实际回答 |
| cases[].response | 正常响应的 status 为 answered 或 refused。多轮跳过映射为 unsupported_multi_turn，执行失败映射为 error。后两者的排名为 null，避免误算有效零分 |
| cases[].expected | 与 expected.json 同形，取持久化的四项分值、题号、k 和 judge_status。只有有效分数为数值 |
| cases[].status、error、scores | 分别为执行状态、错误码和逐指标状态。判断指标以 scores 为准，不能只凭分值为 null 或实际拒答推断。后端 failed 对应看板 scoring_failed |
| scores.faithfulness.reason | 有效响应缺少生成上下文时为 context_missing，忠实度显示“待补充上下文”。相关性保持 judge_disabled。两项均未评分，问答失败原因单独读取 error |
| metrics | 与运行汇总使用相同的逐指标分母和状态计数。无有效题时 mean 为 null |
| chunks、source_file、source_text | 分块与题集版本绑定。内置样例在导入时保存手册原文。自带清单可传 chunks.source_text，未提供则返回 null。source 仅作来源标识，服务端不按该路径读文件 |

Q1 的批次响应节选如下。完整的单题内容可对照上表所列四个样例文件。

```json
{
  "ranking_stage": "post_rerank",
  "case_count": 1,
  "cases": [{
    "case": {"case_id": "Q1", "reference_chunk_ids": ["A", "B"]},
    "response": {"status": "answered", "ranked_chunk_ids": ["B", "C", "B"]},
    "expected": {
      "case_id": "Q1", "k": 3, "recall": 0.5, "precision": 0.3333333333333333,
      "faithfulness": null, "relevancy": null, "judge_status": "not_run"
    }
  }]
}
```
