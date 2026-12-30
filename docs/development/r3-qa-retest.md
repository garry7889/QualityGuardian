# R3 QA 复测记录

[Issue #48](https://github.com/garry7889/QualityGuardian/issues/48) · [PR #54 评审](https://github.com/garry7889/QualityGuardian/pull/54#issuecomment-8205172368) · 2026-12-30

**离线与本机 HTTP 验收通过。** 基于 `develop@bbf06c3`，修复及自动化用例见 [56aa26d](https://github.com/garry7889/QualityGuardian/commit/56aa26df13a744fdb78fee2c64cb44177e63ac76)。本次按[用例表第 15 节](test-cases.md#15-r3-实验退步复测与报告导出)验算。真实 Q5 另由 [#51](https://github.com/garry7889/QualityGuardian/issues/51) 跟踪，保留 #48 待团队核销。

## 最终结果

使用 Windows 11 x64、PowerShell 7.6.9、Python 3.12.15、SQLite 3.53.1、独立 MySQL 8.0.31、Node 22.22.2、npm 10.9.7 和 Vitest 3.2.7。使用干净源码副本、新虚拟环境、锁定依赖及专用临时库，未加载本地服务凭据。外部问答、裁判均用模拟响应。

| 验证范围 | 通过 | 失败 | 跳过 | 核对结果 |
| --- | ---: | ---: | ---: | --- |
| SQLite 全量 pytest | 178 项及 65 个子测试 | 0 | 0 | 空库顺序迁移、重跑、接口及 Word 检查均通过 |
| MySQL 全量 pytest | 178 项及 65 个子测试 | 0 | 0 | 另建临时实例和空库，复测后关闭实例 |
| R3 对比单测（已含在全量） | 23 | 0 | 0 | 原 22 项，加 1 项四题手算对照 |
| 前端常规 Vitest | 69 | 0 | 24 | HTTP 用例默认跳过，单独运行见下一行 |
| 统一 HTTP | 24 | 0 | 0 | R1 文件 12、R2 文件 10、R3 文件 2，未手动设置开关 |

前端类型检查与生产构建、依赖一致性、Q1 样例和 T7-1 归档检查均通过。Q1 的 Recall@3 为 0.5，Precision@3 为 1/3。两库首次执行均依次应用 `001_initial.sql`、`002_r2.sql`、`003_receipt_resolution.sql`、`004_us26_reviews.sql`、`005_experiment_report.sql`。第二次均未重复应用脚本。[迁移顺序及幂等断言](../../backend/tests/integration/test_migrations.py)保持原样，未改部署库历史。

## 正式题集第二人抽检

[正式题集](../product/T7-3-评测集-50题标注草稿.json)版本 `qg-v1.0-20261228`。按 [PO 初审](../product/r2-po-review.md) 与 `chunk_manifest.boundary_resolution_notes`，从 50 题中抽检全部 5 条跨块或重叠裁决。[T7-1 冻结清单](../collaboration/snapshots/t7-1-11docs-170-child-chunks-2026-12-28.json)含 11 份文档、170 个子块。下表列块号前八位，链接定位到清单中的编号及正文。

**第二人复核记录**　2026-12-30，独立于 PO 初审的复核人 `w78994` 在项目工作会话逐项核对后，确认五项均同意、无分歧，授权按账号记录。保留现有映射，未改标答和参考块。该结论仅覆盖下表五条。

| 题号及裁决 | 证据位置 | 判断依据 | 结论及分歧处理 |
| --- | --- | --- | --- |
| QG-014 E2 | D06 第 2 页第五条三，[e1f2709b](../collaboration/snapshots/t7-1-11docs-170-child-chunks-2026-12-28.json#L627) | 主块已含质保外客户付寄出、公司付寄回。下一块 `dbe3b99d` 重复尾句，不能再增召回分母。 | 同意，E1、E2 合用一块，无分歧。 |
| QG-024 E2 | D03 供电验收表，[fdc88ff7](../collaboration/snapshots/t7-1-11docs-170-child-chunks-2026-12-28.json#L357)，D01 输入电压 `51a5127a` | 选完整表头与 22–26 V 标准所在块，舍去残缺表头的重叠块 `1e9ebd33`。20 V 在 9–36 V 输入范围内，现场验收不通过。 | 同意，两处不同标准均保留，无分歧。 |
| QG-011 E1 | D05 第八条，[a77c103c](../collaboration/snapshots/t7-1-11docs-170-child-chunks-2026-12-28.json#L1158) | 试用期届满前 15 个工作日提交，直属主管填写评估意见，部门负责人审批。三项均可定位。 | 同意，保留一块，无分歧。 |
| QG-030 E1 | D05 第十二条，[33fa85f1](../collaboration/snapshots/t7-1-11docs-170-child-chunks-2026-12-28.json#L1176)，D11 第七条 `b3fc3474` | 9:45 在 8:30–10:00 弹性区间内。满 8 小时不单计迟到，仍须遵守 10:00–16:00 核心时段。后两项结合 E2 查证。 | 同意，两块共同覆盖要点，无分歧。 |
| QG-031 E1 | D11 第八条，[b3fc3474](../collaboration/snapshots/t7-1-11docs-170-child-chunks-2026-12-28.json#L1320)，第九条 `e4f7c847` | 主块包含法定 5、10、15 天三档。累计工龄 12 年取 10 天，司龄 2 年另加福利假 2 天，合计 12 天。 | 同意，保留法定与福利两块，无分歧。 |

## 报告验算

[HTTP 首条用例](../../frontend/qa/r3-http.spec.js)在临时服务创建 Q1 两轮模拟运行。固定同一 `experiment_id` 比对报告页、`GET /experiments/{E}/report` 和 `report.docx`。运行号和题集号每次生成，按本次返回值核对。两轮请求及生效 top-k 均为 3，计分 k 从 2 改为 3，重排从关到开。两项发生变化，页面显示无法单独归因。

| 指标 | 基线 | 实验 | 差值 | 共同有效 | 排除与原因 |
| --- | ---: | ---: | ---: | ---: | --- |
| Recall@2 | 1.000 | 0.500 | −0.500 | 1 | 0 |
| Precision@2 | 1.000 | 0.500 | −0.500 | 1 | 0 |
| Faithfulness | — | — | — | 0 | 1，Q1 两轮裁判均未启用 |
| Relevancy | — | — | — | 0 | 1，Q1 两轮裁判均未启用 |

- 基线 [A,B,C]，实验 [B,C,A]。共同 k=2 下实验漏检 A。页面趋势两项生成指标为 `null`，图表断线。点击复测只执行一题，两项均为“仍退步”，再读原快照内容一致。
- Word 表格、JSON 和页面的数值、样本量与排除原因一致。生成项 JSON 为 `null`，Word 和页面显示破折号。六条限制逐条核对，涵盖多项变化、配置不全、额外配置变化、离线模拟、小样本与共同截断。三处结论均为“共 0 项题目指标改善，2 项退步。保留观察结果，先核实控制变量与证据。”
- 对同一输入另行导出抽查，DOCX 共 19 个成员，解析 15 个 XML 和 3 个关系文件，原问题、回答、上下文及认证头标记命中数为 0。[后端导出测试](../../backend/tests/integration/test_r3_api.py)另向题目、回答、上下文、配置和复核备注注入合成标记，扫描 JSON 与压缩包所有成员。模拟凭据、认证头、主机、日志路径及人工备注均未泄露。未归档原始回执、下载文件或数据库。

## 原问题复现

[原提交 8928bc7](https://github.com/garry7889/QualityGuardian/commit/8928bc78ce43444adb9c2135a5e7f7ccc2d1a386) 的 Python 3.11 环境未完成集成测试。原记录中的 17 项单测、前端 58 通过及 23 跳过、Q1 未执行均已更正。原 PR 与评审复核结果为 22 项对比单测、前端 69 通过及 24 跳过、Q1 通过。以下故障仅在旧版隔离副本复现。

| 旧版操作 | 旧版结果 | 修复后 |
| --- | --- | --- |
| `python -B -m pytest backend/tests/integration/test_migrations.py -q` | 顺序断言失败。两库均重复加入 `004_experiment_report.sql`。评审记录双库各 176 项通过、1 项失败。 | 移除两份重复脚本。004 仅用于 US26，005 用于实验报告。 |
| 清除开关后执行 `python -B -m frontend.qa.run_http` | 22 通过、2 跳过。 | 子进程显式启用 R3，24 通过。独立反例中强制关闭 R3，入口在 22/24 时报告失败。 |
| 仅在旧副本设置 `$env:QA_R3_HTTP='1'` 后重跑 | 22 通过、2 失败。服务用 18011，R3 断言要求 18425。 | 三套用例均限定 `http://127.0.0.1:18011`。R3 各自建题集和运行，移除未使用的预置实验与环境变量。 |

## 复现命令

从仓库根目录打开新的 PowerShell 7 会话。使用干净副本和空闲的 18011 端口。先准备[独立 MySQL 测试空库](../../backend/README.md)及专用连接串。下列命令在本机交互读取连接串，不把凭据写入脚本或命令历史。

```powershell
$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $true
$env:PYTHONUTF8 = '1'
$env:PYTHON_DOTENV_DISABLED = '1'
$env:RAGAS_DO_NOT_TRACK = 'true'
foreach ($key in 'R1_TEST_MYSQL_URL','QA_R1_HTTP','QA_R2_BOARD','QA_R2_PENDING','QA_US26','QA_R3_HTTP') {
    Remove-Item "Env:$key" -ErrorAction SilentlyContinue
}
uv venv --python 3.12 .venv
$py = (Resolve-Path .\.venv\Scripts\python.exe).Path
uv pip sync --python $py backend/requirements.txt
uv pip check --python $py
pwsh -NoProfile -File ./scripts/check-examples.ps1
& $py -B -m scripts.check_t7_1
& $py -B -m pytest backend/tests/unit/test_r3_comparison.py -q

# SQLite 使用新文件。第二次迁移不应再出现 Applied。
$db = Join-Path $env:TEMP ("qg-r3-" + [guid]::NewGuid() + ".sqlite3")
$env:DATABASE_URL = 'sqlite://' + $db.Replace('\','/')
try {
    & $py -B -m backend.storage.migrate
    & $py -B -m backend.storage.migrate
} finally {
    Remove-Item Env:DATABASE_URL
}
& $py -B -m pytest backend/tests -q --tb=short

# 只使用可写入合成数据的专用 MySQL 空库。
$env:R1_TEST_MYSQL_URL = Read-Host '独立测试库的 mysql:// 连接串' -MaskInput
try {
    if ($env:R1_TEST_MYSQL_URL -notmatch '^mysql://') { throw '请提供 MySQL 测试库' }
    $env:DATABASE_URL = $env:R1_TEST_MYSQL_URL
    & $py -B -m backend.storage.migrate
    & $py -B -m backend.storage.migrate
    Remove-Item Env:DATABASE_URL
    & $py -B -m pytest backend/tests -q --tb=short
} finally {
    Remove-Item Env:DATABASE_URL,Env:R1_TEST_MYSQL_URL -ErrorAction SilentlyContinue
}

npm.cmd --prefix frontend ci --no-fund --no-audit
npm.cmd --prefix frontend run typecheck
npm.cmd --prefix frontend run test
npm.cmd --prefix frontend run build
& $py -B -m frontend.qa.run_http
git diff --check
```

统一 HTTP 入口自行管理临时 SQLite、Uvicorn 和 Vitest 子进程。图表在 jsdom 中核对配置，外部服务使用模拟传输。实际跨组调用和视觉验收不计入自动化通过数。

## 待补真实联调

[#35](https://github.com/garry7889/QualityGuardian/issues/35) 的真实 Q5 延期工作由 [#51](https://github.com/garry7889/QualityGuardian/issues/51) 统一跟踪。仍需 T7-2 提供脱敏 `qa_q5.json`、同次检索记录和已授权通道，结合同代次 T7-1 清单按 `trace_id` 核对。当前仅核验归档快照，未调用真实上游或付费裁判，不能据此判断线上质量。

Agent 辅助复现故障、修订自动化测试、执行隔离复测、核对证据位置并整理记录。五条边界结论由复核人确认，真实联调与最终验收由团队另行记录。
