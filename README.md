# QualityGuardian · 质量卫士

本仓库由 T7-3 小组独立维护。我们用同一批问题评估企业知识库能否找全证据、回答是否有据且切题，再比较不同参数下的表现，给出调优建议。

**当前进度**　R1 后端、测试与 PO 拍板已合入 `develop`，前端正收尾最后修复与界面优化；R2 任务总单与各角色 Issue 已就绪，可并行启动 R2 开发。

**新成员开工入口**　先看[R2 任务总单与 Issue](docs/development/r2-plan.md)（首轮归档见[R1 任务总单](docs/development/r1-plan.md)）认领任务 → 查阅[角色说明](docs/development/start.md)与[Git 协作手册](docs/development/workflow.md)拉分支协作 → 让 AI 辅助前先读[Agent 指南](AGENTS.md) → 跨组接口现状见[T7-1 / T7-2 对接清单](docs/collaboration/README.md)

在仓库根目录用 PowerShell 7 运行 `pwsh -NoProfile -File ./scripts/check-examples.ps1`，核验[离线样例](docs/development/contract.md)。预期 Recall@3 为 0.5，Precision@3 为 1/3。

## 一、整体框架

T7-1 知识中枢提供原文和分块，供我们标注评估集。T7-2 问答大脑提供待评估的问答结果。

```text
评估集 → 批量提问 → 收集检索排名、生成上下文和回答 → 计算指标 → 看板与调优报告
```

| 目录 | 职责 |
| --- | --- |
| [request/](request/) | 存放需求说明书和两份跨组对接确认表 |
| [docs/](docs/) | 记录协作约定、开发方案和交付要求 |
| [examples/](examples/) | 存放模拟数据，供组员在外部服务就绪前独立开发和测试 |
| [backend/](backend/README.md) | 管理评估集、执行评估、保存结果并对比实验 |
| [frontend/](frontend/README.md) | 展示指标变化，帮助组员追查单题得分原因 |

## 二、目录分工

### 后端与前端

| 目录 | 职责 |
| --- | --- |
| `backend/datasets/` | 导入并校验问题、标准答案和参考分块，交给执行模块 |
| `backend/runner/` | 逐题调用适配模块，将返回结果交给评分模块，记录失败并支持重跑 |
| `backend/adapters/` | 将 T7-1、T7-2 或模拟数据转换为本组统一格式 |
| `backend/evaluation/` | 用排名计算召回率和精确率，用模型裁判评估回答的忠实度和相关性 |
| `backend/storage/` | 保存运行配置、原始结果和逐题评分，供复核与对比 |
| `backend/experiments/` | 每轮只改变 top-k、分块大小或重排序开关中的一项，对比基线结果 |
| `frontend/src/` | 用 ECharts 展示四项指标、变化趋势和分组对比，提供逐题明细 |
| `backend/tests/` | 验证数据校验、指标计算和任务执行是否符合预期 |

### 文档与样例

| 目录 | 内容 |
| --- | --- |
| `docs/product/` | 产品待办列表、用户故事、验收标准和看板原型 |
| `docs/collaboration/` | T7-1、T7-2 对接约定和联调步骤 |
| `docs/development/` | 本组架构、数据模型和开发计划 |
| `docs/delivery/` | API 文档、评估报告和验收清单 |
| `examples/knowledge/` | 测试原文与对应的父子分块 |
| `examples/qa/` | 同一问题的检索排名、生成上下文和最终回答 |
| `examples/evaluation/` | 对应的评估题目、标准答案、参考分块和预期得分 |
