# BE-01 · 质量卫士架构索引

[概要设计说明书 v0.5（Word）](./T7-3-质量卫士概要设计说明书.docx) 记录设计方案。[首轮任务卡](./start.md) 记录实现范围。R1 后端已支持本地题集发布、模拟运行及证据回查。

| 评审问题 | 说明书位置 | 核对内容 |
| --- | --- | --- |
| 模块之间传什么？ | 第 2–7 节，图 3 | 开发人员核对前后端分工及适配器边界。 |
| 失败后能否安全重跑？ | 第 9–12 节，图 5 | 开发与测试人员核对重试次数、请求关联和重复计数。 |
| 哪些案例进入回归集？ | 第 13–16 节，图 7 | 评测人员复核证据，确认后加入候选集，保留本轮分母。 |
| 如何部署和恢复？ | 第 17–23 节，图 8 | 开发与测试人员核对授权、存储和恢复条件。 |
| 28 条故事是否覆盖？ | 第 25 节 | PO 核对范围和验收口径。 |

## Q1 数据流

1. [后端](../../backend/README.md)用题集和分块核对参考块 A、B。向问答服务只发送问题、必要历史和运行参数。
2. 问答适配器交给评分模块排名 B、C、B。截取前三位后去重，只有 B 命中。评分模块将分数、状态与证据交给存储。
3. [前端](../../frontend/README.md)从后端读取结果。看板显示召回率 1/2、精确率 1/3，未运行的裁判显示“未评分”。

## 运行与验证

在仓库根目录使用 PowerShell 7 执行[固定样例检查](./contract.md)，无需网络和数据库。

```powershell
pwsh -NoProfile -File ./scripts/check-examples.ps1
```

已验证输出为 `PASS Q1 Recall@3=0.5 Precision@3=0.333333333333333`。脚本仅检查固定样例。空排名、缺排名、预期拒答等由后端测试独立验证。

从仓库根目录按[后端 README](../../backend/README.md)安装锁定依赖，使用 Python 3.12.15 运行以下命令。SQLite 与 MySQL 8.0.31 分别通过 30 项测试。启动后执行 README 中的 Q1 请求，预期命中 B、遗漏 A，生成指标为 `not_run`。真实联调前按[协作清单](../collaboration/README.md)确认接口与授权。

```powershell
$py = '.\backend\.venv\Scripts\python.exe'
& $py -m backend.storage.migrate
& $py -m pytest backend/tests -q
& $py -m uvicorn backend.main:app --host 127.0.0.1 --port 18011
```
