# 给 T7-1 和 T7-2 的第一份对接清单

当前为 T7-3 提案，允许用现有字段名和离线文件反馈。无需提交 Git。请注明版本、联系人、可用时间及暂时不能提供的内容，勿发送凭据或真实用户资料。

## T7-1 知识中枢

请先给一份允许标注的文档、一个父块及对应子块，说明如何按编号回查原文、识别索引版本和处理重建后的编号变化。参考[模拟分块](../../examples/knowledge/chunks.json)。后续确认分块大小、重叠量和版本切换方式。

## T7-2 问答大脑

请用上述语料提供一次完整问答记录，关联请求、排名阶段、有序块编号、生成时实际输入的文本、最终回答、拒答状态和引用。参考[模拟响应](../../examples/qa/response.json)。可用脱敏日志补充 SSE 未包含的数据。后续确认历史回放、结束信号、top-k 和重排开关。

## 首次联调

三组用同一道题核对版本和编号粒度，从排名追到原文，再核对生成上下文。只有引用时不能反推排名或实际上下文。由 T7-3 记录确认日期、双方版本、已验证能力和限制。

## 2026-12-28 联调进展与接口确认（脱敏记录）

本节仅记录已确认的接口口径与待闭环项，严禁写入任何 API Key、SSH 连接密码、指纹或未脱敏会话。

### 对外回复与联调清单（可直接转发）
- 给 T7-1 知识中枢：[t7-1-sync-reply.md](t7-1-sync-reply.md)（Q3–Q8 书面确认回复、分块清单导出与首题联调请求）
- 给 T7-2 问答大脑：[t7-2-sync-followup.md](t7-2-sync-followup.md)（索引归属确认、SSH 凭据补齐、本地完整版 `traces` 协作方案与 `kb: "all"` 边界确认）

### 已确认能力与边界
- **文档分库归属（11 份共享资料）**：
  - `travel`（1 份）：差旅与费用报销管理制度
  - `people`（2 份）：员工手册、考勤与请假管理办法
  - `it`（8 份）：信息安全与数据保护管理规范、GTE-3000 产品技术手册、故障代码速查表、现场安装与维护作业指导书、售后服务政策与质量保证条款、固件升级与版本发布说明、备件供应与退换货说明、客户常见问题解答
  - 正式评测建议按单库指定 `kb`，避免 `all` 混入测试资料；`demo` 与 `empty` 仅用于连通性与空库拒答验证。
- **T7-1 知识中枢**：
  - 支持导出授权范围的分块清单（JSON / CSV，包含 `kb_id`、`chunk_id`、`parent_id`、`content`、`heading_path`、`page`、`generation`、`content_hash`）与按编号回查，支持后期调整分块大小并重导清单配合实验。
  - 已确认 Q1/Q2 接入方案与 Q3–Q8 对接口径；已补齐首题关联条款 **D06《售后服务政策与质量保证条款.pdf》第二条** 重建后现场记录（`doc_id: c29415f6a0364b6599aa4f305dcd1efb`，`generation: eabbcd39b4d24a84a8b51bb2d7ab7cd5`，`parent_id: bdd126aa2c93b0b35836478b984d943277729c3fc2aa8091a61add476ebc56ee`，直接条款子块 `chunk_id: 2f06f41ebe9f121d62b1a71fa7f6dffbc76e1b834045ed6bb8e7695dd9e95aaa` / 同页另一子块 `116c930e7d689060f79e761d33ec9e823c544e839429f0d22179b92aed4cb9ec`），并提醒 T7-2 在 RRF 链路跳过 `0.35` 旧下限过滤。
- **T7-2 问答大脑（`POST /api/v1/qa/answer`）**：
  - 接入形态为 SSH 本地端口转发 + Bearer 鉴权 + 同步 JSON 返回（非流式，本组无需实现 SSE 断流解析；非流式不测首字耗时，改记总耗时 `latency_ms`）。
  - 请求体严格仅接受 `question`、`kb`、`top_k`（整数 1–8，默认 3），附带额外字段返回 `422 INVALID_REQUEST`。
  - 响应返回 `trace_id`、`decision`（`ANSWER` / `INSUFFICIENT`）、`answer`、`citations`、`retrieved_chunk_ids`、`cited_chunk_ids`、`latency_ms`；上游故障返回非 200 状态码（401 / 403 / 422 / 502）单列为调用错误，不降级为 `INSUFFICIENT`。
  - **已确认索引与 `chunk_id` 归属（方案 A）**：首轮直调 T7-1 `POST /api/v1/retrieve`（`mode: "hybrid"`、`top_k: 3`、`threshold: null`），**原样保留 T7-1 原始 64 位小写十六进制 SHA-256 子块 `chunk_id`**；`retrieved_chunk_ids` 表示问答侧排序筛选后候选，T7-1 原始 `results[].chunk_id` 顺序另行记录于同 `trace_id` 配套检索记录中。
  - **版本核对口径**：按各文档各自的 `doc_id`、生效 `generation` 与分块快照时间核对；当前 `offline:1:1024` 仅用于连通与引用回查验证，正式语义评测前再固定在线嵌入模型与索引快照。
  - 后期「重排序开关」实验不新增请求参数，由 T7-2 在服务端切换配置并双方登记实验号、开关状态与服务版本。
- **三组首题联调靶标**：《客户常见问题解答.md》（D09）Q5「整机质保期是多久？」（`kb: "it"`，`top_k: 3`）；若检索同时命中《售后服务政策与质量保证条款.pdf》（D06）第二条的整机质保与凭证顺延条款，一并核对计入有效出处。T7-2 完成切换后将回传同一次请求的脱敏 `qa_q5.json` 与关联检索记录（含 `X-Request-ID`、原始 `results[].chunk_id` 顺序；若执行模型生成，附实际顺序、父块扩展与裁剪后的证据正文）。

### 归档对照文件
- 详细设计评审稿：[T7-3-质量卫士详细设计说明书.docx](../development/T7-3-质量卫士详细设计说明书.docx)
- 详细设计与评测集复查清单：[T7-3-详细设计与评测集复查清单.md](../development/T7-3-详细设计与评测集复查清单.md)
- 50 题评测集正式版（`qg-v1.0-20261228`，`publishable: true`；50/50 已 PO 初审、10/10 拒答查证闭环、40/40 已绑定真实 64 位 `reference_chunk_ids`）：[T7-3-评测集-50题标注草稿.json](../product/T7-3-评测集-50题标注草稿.json)
- T7-1 11 份业务文档生效版本与索引健康快照（三库均 `healthy: true`，共 88 父块 / 170 子块 / 170 向量，`offline:1:1024`）：[t7-1-11docs-version-health-2026-12-28.json](snapshots/t7-1-11docs-version-health-2026-12-28.json)
- T7-1 11 份文档全量 170 条子块正文清单（2026-12-28 20:55:09 同代次，含 `kb_id`、`doc_id`、`generation`、`chunk_id`、`parent_id`、`content_hash`、`content`）：[t7-1-11docs-170-child-chunks-2026-12-28.json](snapshots/t7-1-11docs-170-child-chunks-2026-12-28.json)
- T7-1 首题 Q5 重建后参考分块与三模式检索记录（`bm25` 直接命中 2/2：`Recall@3=1.0`、`Precision@3=2/3`；`hybrid` 与 `vector` 子块直接命中 1/2：`Recall@3=0.5`、`Precision@3=1/3`，第 3 名为 D06 `parent_only`）：[t7-1-q5-three-mode-retrieve-2026-12-28.json](snapshots/t7-1-q5-three-mode-retrieve-2026-12-28.json)

### 待闭环项与当前降级口径
1. **待 T7-2 完成切接并回传首题材料**：T7-2 正在完成向 T7-1 `/retrieve` 的代码切换与 RRF 阈值调整；切换完成后统一接收首题两份脱敏回执及私信补齐的 SSH 连接密码、ED25519 指纹（T7-2 API Key 与 T7-1 三库直连检索凭证均已私下交接，切勿入仓），不阻塞本组 R1/R2 离线开发。
2. **已完成（2026-12-29）· 170 条子块清单归档与 40 题 `reference_chunk_ids` 映射**：T7-1 已交付同代次 170 条子块正文清单，40 道可答题均已完成真实 64 位 SHA-256 子块 ID、代次与 `content_hash` 绑定，并与 Q5 参考块交叉验证一致（详见 [r2-po-review.md](../product/r2-po-review.md)）。
3. **实际入模上下文暂缺（影响忠实度与 RAGAS）**：公开单轮接口响应暂未包含实际入模正文；首题及后续按同 `trace_id` 配套记录或接口升版补齐前，忠实度与 RAGAS 统一标为「待补充上下文，暂不可评测」，严禁拿 `retrieved_chunk_ids` 自行拼接或用引用替代，其余有效指标照常计算。
4. **暂不支持多轮历史（影响 8 道指代题）**：当前公开接口仅支持单次问答；支持多轮前，先推进 42 道单轮题评测，8 道指代消解题（草稿中已标 `requires_multi_turn: true`）单列「当前接口暂不支持多轮」，不混入单轮总分。
