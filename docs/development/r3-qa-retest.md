# R3 QA 复测记录

## #55 封版前整改复测

2026-12-30，以 `develop@00b69ea` 为基线，覆盖 US20–US23。**本地回归通过，T7-1 实际生效分块参数和另一粒度的重建清单待补，独立复审待完成。** 以下正式题集使用归档正文和合成排名。检索分仅用于验证交集与计分规则。未调用外部服务或付费裁判。

### 修复前后

| 操作 | 基线复现 | 本次复测 |
| --- | --- | --- |
| (top_k,k) 从 (3,3) 改为 (5,1)，其余配置固定 | 只报 top_k，无警告 | `changed_factors=["top_k"]`、`other_changes=["k"]`，多项警告为真，共同 k 为 1 |
| 仅改 k 至 1 | JSON 有 k，Word 称未检出差异 | 摘要为“计分位置 k”，无多项警告 |
| 仅切裁判或仅改超时 | 原 Word 摘要只读取三个主因素 | 分别为“裁判启用状态”和“问答超时（秒）”，超时从 30 到 60 秒可回查 |
| 不变、仅改候选数、默认联动 | 需防止误报 | 不变时显示“未检出已知配置差异”。(5,3) 与 (5,5) 均只报候选数变化 |
| 同一份正式题集重新发布 | 50 题均缺锚点，跨版本有效 0 道 | 补齐锚点后 32 道有效。仅破坏 QG-001 的锚点时 31 道有效 |

[后端对照](../../backend/tests/integration/test_r3_api.py)覆盖正反方向、回执冲突、旧快照只读及报告脱敏。[离线对照](../../frontend/src/views/__tests__/Experiments.spec.ts)覆盖独立计分、联动、裁判、策略和导出。[HTTP 用例](../../frontend/qa/r3-http.spec.js)按实验号重新读取页面和 Word，核对四行指标、分母、排除原因、变化项、警告和结论。

### 正式 50 题与跨粒度对齐

按[导入步骤](../delivery/r3-experiments-api.md#正式-50-题的导入与重标)核对 11 份文档、88 个父块、170 个子块及正文摘要。收到的 170 条附件与仓库清单逐条一致。原始索引标识为 `t7-1:2026-12-28T20:55:09+08:00:offline:1:1024`，来自[健康快照](../collaboration/snapshots/t7-1-11docs-version-health-2026-12-28.json)和同次 Q5 记录。快照没有生效子块大小，`chunk_size=null`，保留实际配置未核实的提示。[Q6](../collaboration/t7-1-sync-reply.md) 的 800/220/32 是默认参数，未写入归档。

[自动化验证](../../backend/tests/integration/test_r3_alignment.py)在两库分别导入、校验、发布，不剔除任何行。40 道可答题共 61 条有效证据，10 道拒答题参考集为空。用各自版本的参考块顺序构造本地模拟排名，重排关闭、计分 k=3、裁判关闭。表内每格为共同有效数 / 排除数。

| 场景 | 题号并集 | Recall | Precision | Faithfulness | Relevancy |
| --- | ---: | ---: | ---: | ---: | ---: |
| 同一次发布，候选数 3 → 5 | 50 | 32 / 18 | 32 / 18 | 0 / 50 | 0 / 50 |
| 相同内容分两次发布，候选数 3 → 5 | 50 | 32 / 18 | 32 / 18 | 0 / 50 | 0 / 50 |
| 后一版缺 QG-001 锚点 | 50 | 31 / 19 | 31 / 19 | 0 / 50 | 0 / 50 |
| 后一版误用 QG-002 的锚点 | 50 | 31 / 19 | 31 / 19 | 0 / 50 | 0 / 50 |
| 仅选多跳题，分两次发布 | 12 | 12 / 0 | 12 / 0 | 0 / 12 | 0 / 12 |
| 本地 160 → 96 字符，候选数固定 3 | 50 | 32 / 18 | 32 / 18 | 0 / 50 | 0 / 50 |

正常排除 10 道预期无证据的拒答题和 8 道单列的多轮题。两个反例都只给 QG-001 增加 `anchor_unaligned`。未采集上下文、未启用裁判时两项生成均值和差值为 null。跨粒度时 `cross_granularity=true`，仅 Recall、Precision 有 `observation_only=true`。

### 本地重标与人工抽查

[重标脚本](../../scripts/r3_local_chunks.py)按原清单顺序，在每条归档正文内按 Unicode 字符实切，步长等于窗口宽度，无新增重叠，不跨条拼接。保留原清单既有的重叠。输入顺序、文档号、原块号与正文摘要共同确定版本后缀。两版均由本地生成，不能用于 T7-1 真实调用。

| 映射 | 本地版本 | 非空子块 | 有效证据 | 拒答空集 |
| --- | --- | ---: | ---: | ---: |
| [160 字符](../delivery/r3-55/map-160.csv) | `local-r3-v1-160-9db1b2a09c61a686` | 280 | 61 | 10 |
| [96 字符](../delivery/r3-55/map-96.csv) | `local-r3-v1-96-9db1b2a09c61a686` | 399 | 61 | 10 |

CSV 按题号与证据号回查。位置 `40:197-214` 表示原清单第 40 条正文的字符区间 [197,214)，偏移从 0 起。新块号如 `L96-040-192` 表示该条从第 192 个偏移开始的 96 字符窗口。按原文摘录和必要表头定位，忽略表格分隔符与空白，重叠时优先采用 PO 已选位置，找不到或无法唯一确定时停止。按本版覆盖区间重新建立参考集与多跳要点，并逐题去重。

**w78994 于 2026-12-30 确认以下五项的两版抽查通过。** 仅覆盖表内边界，未代签全量或独立复审。

| 题号 | 归档条目序号 | 核对依据 | 160 / 96 字符版去重块数 |
| --- | --- | --- | ---: |
| QG-011 | 129 | 届满前 15 个工作日，主管填写意见，部门负责人审批 | 2 / 1 |
| QG-014 | 70 | 质保外客户付寄出、公司付寄回，续行共用块不重复计 | 2 / 2 |
| QG-024 | 5、40 | 表头与数值均保留，20 V 在输入范围内，低于验收下限 22 V | 3 / 3 |
| QG-030 | 131、147 | 8:30–10:00 弹性区间、满 8 小时与 10–16 时核心时段 | 3 / 4 |
| QG-031 | 147、149 | 累计 12 年得 10 天，司龄 2 年另加 2 天 | 3 / 3 |

### 同一快照的报告证据

[Edge 页面](../delivery/r3-55/page.png) · [冻结 JSON](../delivery/r3-55/report.json) · [页面下载的 Word](../delivery/r3-55/report.docx)

三件材料均对应实验 `c373333dd50c4958a427f174a25b190c`。用合成 Q1、模拟清单大小 512、重排关闭，排名从 [A,B,C] 改为 [C,A,B]，参数从 (3,3) 改为 (5,1)。页面和 Word 都列出“候选数量 top-k、计分位置 k”和“多项变化，无法单独归因”。共同位置 1 处，Recall 为 0.500 → 0.000，Precision 为 1.000 → 0.000，各 1 道共同题。两项生成各排除 1 道，均为裁判未运行。结论保留观察结果。Word 16.0 只读打开为一页，检查四行表格和全部 19 个压缩包成员，未发现题干、标答、回答、上下文及认证标记。

### 环境与最终回归

Windows 11 x64，PowerShell 7.6.9，Python 3.12.15，Node 22.22.2，npm 10.9.7，Vitest 3.2.7。禁用本地 dotenv，使用专用空库。SQLite 与 MySQL 均顺序执行 001–005，再运行无重复迁移。独立 MySQL 实例验证后关闭。

| 命令或检查 | 通过 | 失败 | 跳过 |
| --- | ---: | ---: | ---: |
| SQLite 3.53.1，`python -B -m pytest backend/tests -q` | 191 项及 65 个子测试 | 0 | 0 |
| MySQL 8.0.31，设置专用 `R1_TEST_MYSQL_URL` 后同命令 | 191 项及 65 个子测试 | 0 | 0 |
| R3 专项，含在全量内 | 67 | 0 | 0 |
| `npm.cmd --prefix frontend run test` | 79 | 0 | 25 |
| `python -B -m frontend.qa.run_http` | 25 | 0 | 0 |

常规前端跳过的 25 项均由统一 HTTP 入口执行，R1、R2、R3 分别为 12、10、3 项。另执行以下命令，样例 Recall@3 为 0.5、Precision@3 为 1/3，归档核验、类型检查、构建及迁移幂等均通过。迁移前将 `DATABASE_URL` 指向专用测试库，运行全量测试前清除此变量。

```powershell
python -B -m backend.storage.migrate
python -B -m backend.storage.migrate
pwsh -NoProfile -File ./scripts/check-examples.ps1
python -B -m scripts.check_t7_1
python -B -m pytest -q backend/tests/integration/test_r3_alignment.py backend/tests/integration/test_r3_api.py backend/tests/unit/test_r3_comparison.py
npm.cmd --prefix frontend run typecheck
npm.cmd --prefix frontend run build
```

Agent 辅助复现、实现、生成映射、核对报告和执行回归。T7-1 需提供原代次实际参数、另一次重建的健康快照和全量子块。到位后应重新标注、抽查并测正式跨粒度实验。实验方案与人工验收衔接 #43，材料归档衔接 #44，真实问答联调由 #51 跟踪。#55 留待证据补齐并经独立复审后关闭。

## #48 和 #54 原始复测记录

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
