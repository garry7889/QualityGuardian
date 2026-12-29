<script setup lang="ts">
import { causeFor } from '@/domain/experiments'
import CauseBadge from '@/components/CauseBadge.vue'
import { isRefusalMismatch } from '@/domain/summarize'
import { computed, ref, watch } from 'vue'
import { RouterLink, useRoute, useRouter } from 'vue-router'
import { dataSourceMode, qualityApi } from '@/api'
import { buildRetrievalEvidence } from '@/domain/evidence'
import type { RetrievalEvidence } from '@/domain/evidence'
import {
  CASE_STATE_LABELS,
  caseStateTone,
  dataWarningLabel,
  metricLabel,
  metricStatusClass,
  metricStatusLabel,
  scenarioLabel,
  transitionLabel,
  valueDisplay,
} from '@/domain/metrics'
import type { EvaluationBatch, EvaluationCase, MetricValue } from '@/domain/types'
import { buildListBackLocation } from '@/composables/listContext'
import StatusBadge from '@/components/StatusBadge.vue'
import JudgePanel from '@/components/JudgePanel.vue'
import AttemptHistory from '@/components/AttemptHistory.vue'
import OriginalTextView from './OriginalTextView.vue'

const route = useRoute()
const router = useRouter()
const batch = ref<EvaluationBatch | null>(null)
const loading = ref(true)
const error = ref('')
const selectedChunkId = ref<string | null>(null)
const originalTextRef = ref<InstanceType<typeof OriginalTextView> | null>(null)

function routeParam(value: string | string[] | undefined): string {
  if (Array.isArray(value)) return value[0] ?? ''
  return value ?? ''
}

const batchId = computed(() => routeParam(route.params.batchId))
const routeId = computed(() => routeParam(route.params.caseId))
const byAttempt = computed(() => dataSourceMode === 'http' && !!sourcePage.value)
function detailKey(item: EvaluationCase) {
  return byAttempt.value ? item.attemptId : item.caseId
}
const caseIndex = computed(() => {
  const rows = batch.value?.cases ?? []
  if (byAttempt.value && (!routeId.value || routeId.value === 'unresolved')) return -1
  const matches = rows.filter(item => detailKey(item) === routeId.value)
  return matches.length === 1 ? rows.indexOf(matches[0]) : -1
})
const caseItem = computed<EvaluationCase | null>(() =>
  caseIndex.value >= 0 ? batch.value?.cases[caseIndex.value] ?? null : null,
)
const caseId = computed(() => caseItem.value?.caseId ?? '')
const prevCaseId = computed(() =>
  caseIndex.value > 0 ? detailKey(batch.value!.cases[caseIndex.value - 1]) ?? null : null,
)
const nextCaseId = computed(() => {
  const total = batch.value?.cases.length ?? 0
  return caseIndex.value >= 0 && caseIndex.value < total - 1
    ? detailKey(batch.value!.cases[caseIndex.value + 1]) ?? null
    : null
})

const evidence = computed<RetrievalEvidence | null>(() =>
  caseItem.value ? buildRetrievalEvidence(caseItem.value, batch.value?.k ?? 3) : null,
)
const sourcePage = computed(() => ['report', 'experiments'].includes(String(route.query.from)) ? String(route.query.from) : '')
const backLocation = computed(() => sourcePage.value
  ? { name: sourcePage.value, query: { ...route.query, from: undefined } }
  : buildListBackLocation(batchId.value))
const failureCause = computed(() => {
  const c = caseItem.value
  if (!batch.value || !c) return null
  const low = [...Object.values(c.retrieval), ...Object.values(c.generation)]
    .some(m => m.status === 'valid' && m.value != null && m.value < 0.5)
  return c.attribution || sourcePage.value || low || c.flags.scoringFailed ? causeFor(batch.value, c) : null
})
const chunksById = computed(() => new Map((batch.value?.chunks ?? []).map((chunk) => [chunk.id, chunk])))
const selectedChunk = computed(() =>
  selectedChunkId.value ? chunksById.value.get(selectedChunkId.value) : undefined,
)
const generationItems = computed(() => {
  if (!caseItem.value) return []
  return [
    { label: 'Faithfulness', metric: caseItem.value.generation.faithfulness },
    { label: 'Relevancy', metric: caseItem.value.generation.relevancy },
  ]
})

function retrievalNote(
  kind: 'recall' | 'precision',
  item: EvaluationCase,
  ev: RetrievalEvidence | null,
): string {
  if (item.state === 'unsupported_multi_turn') return '多轮单列，不参与单轮汇总'
  const metric = kind === 'recall' ? item.retrieval.recallAtK : item.retrieval.precisionAtK
  if (metric.status === 'not_applicable') return '不计入检索有效题分母'
  if (metric.status === 'missing') return '上游未提供有序排名'
  if (metric.status === 'scoring_failed') return '未生成有效得分，不计为 0'
  if (metric.status === 'not_run') return '缺少检索评分'
  if (!ev?.available) return '上游未提供有序排名'
  if (kind === 'recall') {
    return ev.referenceIds.length
      ? `命中 ${ev.hits} / 参考 ${ev.referenceIds.length}`
      : '无有效参考集'
  }
  return `命中 ${ev.hits} / k ${ev.k}`
}

const retrievalItems = computed(() => {
  const item = caseItem.value
  if (!item) return []
  return [
    {
      key: 'recall' as const,
      label: metricLabel('recallAtK', batch.value?.k ?? 3),
      metric: item.retrieval.recallAtK,
      fraction:
        item.retrieval.recallAtK.status === 'valid'
          ? evidence.value?.recallFraction ?? '—'
          : '—',
      note: retrievalNote('recall', item, evidence.value),
    },
    {
      key: 'precision' as const,
      label: metricLabel('precisionAtK', batch.value?.k ?? 3),
      metric: item.retrieval.precisionAtK,
      fraction:
        item.retrieval.precisionAtK.status === 'valid'
          ? evidence.value?.precisionFraction ?? '—'
          : '—',
      note: retrievalNote('precision', item, evidence.value),
    },
  ]
})

const rankingNote = computed(() => {
  if (!caseItem.value) return ''
  if (caseItem.value.state === 'unsupported_multi_turn') return '多轮单列'
  if (caseItem.value.state === 'error') return '执行失败'
  if (caseItem.value.expectedRefusal === true) return '不适用'
  if (caseItem.value.expectedRefusal === null) return '意图未知'
  if (caseItem.value.flags.missingRanking) return '缺失'
  return `前 k = ${batch.value?.k ?? 3} 位计分`
})

const rankingEmptyText = computed(() => {
  const item = caseItem.value
  if (!item) return ''
  if (item.state === 'unsupported_multi_turn') {
    return '当前接口暂不支持多轮，这道指代题单列展示，不计算单轮排名。'
  }
  if (item.state === 'error') return '执行失败，未生成有效检索排名。'
  if (item.expectedRefusal === true) return '预期无证据拒答，检索排名不适用。'
  if (item.expectedRefusal === null) return '缺少预期回答意图，不能推断空排名的适用性。'
  if (item.flags.missingRanking) return '排名数据缺失。'
  if (
    item.retrieval.recallAtK.status === 'valid' ||
    item.retrieval.precisionAtK.status === 'valid'
  ) {
    return '空排名，按约定计为有效 0 分。'
  }
  return '空排名，但当前没有有效检索得分。'
})

interface DetailAlert {
  tone: string
  title: string
  detail: string
}

const alerts = computed<DetailAlert[]>(() => {
  const item = caseItem.value
  if (!item) return []
  const result: DetailAlert[] = []
  if (item.state === 'error') {
    result.push({
      tone: 'status-scoring-failed',
      title: '执行失败',
      detail: item.executionError
        ? `后端错误：${item.executionError}；检索指标未能完成，生成指标未评分。`
        : '问答执行失败，检索指标未能完成，生成指标未评分。',
    })
  }
  if (item.state === 'unsupported_multi_turn') {
    result.push({
      tone: 'status-unsupported',
      title: '当前接口暂不支持多轮',
      detail: '该指代消解题单列展示，不进入单轮总分，也不会被当成 0 分。',
    })
  }
  if (item.flags.pendingContext) {
    result.push({
      tone: 'status-pending',
      title: '待补充上下文（忠实度暂不可评）',
      detail: '上游未返回实际入模上下文；忠实度暂不可评，相关性独立按裁判状态展示。',
    })
  }
  if (item.flags.missingRanking && item.state !== 'error') {
    result.push({
      tone: 'status-missing',
      title: '检索排名数据缺失',
      detail: '上游没有返回有效有序排名，检索指标显示数据缺失，不计入有效题均值。',
    })
  }
  if (item.flags.scoringFailed && item.state !== 'error') {
    result.push({
      tone: 'status-scoring-failed',
      title: '指标评分失败',
      detail: '后端返回 failed 状态，对应指标显示评分失败，不能写成 0 分。',
    })
  }
  if (isRefusalMismatch(item)) {
    result.push({
      tone: 'status-missing',
      title: '拒答预期与实际不一致',
      detail: item.expectedRefusal
        ? '预期无证据拒答，但实际返回了回答。'
        : '预期可以回答，但实际返回了拒答。',
    })
  }
  if (item.dataWarning) {
    result.push({
      tone: 'status-missing',
      title: dataWarningLabel(item.dataWarning),
      detail: '题目标注与参考块存在矛盾或缺少预期意图；不据此猜测状态，保留原始评分结果。',
    })
  }
  return result
})

function chunkText(chunkId: string): string {
  return chunksById.value.get(chunkId)?.text ?? '未找到该分块的原文文本'
}

const retrievalNotApplicable = computed(() => {
  const metrics = caseItem.value?.retrieval
  return metrics?.recallAtK.status === 'not_applicable' || metrics?.precisionAtK.status === 'not_applicable'
})

function referenceTone(chunkId: string): string {
  if (caseItem.value?.state === 'unsupported_multi_turn') return 'status-unsupported'
  if (caseItem.value?.state === 'error') return 'status-scoring-failed'
  if (retrievalNotApplicable.value) return 'status-not-applicable'
  if (!evidence.value?.available) return 'status-missing'
  return evidence.value.hitIds.includes(chunkId) ? 'status-valid' : 'status-missed'
}

function referenceLabel(chunkId: string): string {
  if (caseItem.value?.state === 'unsupported_multi_turn') return '不适用'
  if (caseItem.value?.state === 'error') return '执行失败'
  if (retrievalNotApplicable.value) return '不适用'
  if (!evidence.value?.available) return '数据缺失'
  return evidence.value.hitIds.includes(chunkId) ? '命中' : '遗漏'
}

function rowTone(hit: boolean): string {
  return hit ? 'status-valid' : 'status-missed'
}

function generationNote(metric: MetricValue): string {
  if (metric.transition === 'context_missing') return transitionLabel('context_missing')
  if (metric.transition === 'multi_turn_unsupported') return transitionLabel('multi_turn_unsupported')
  return metric.reason ?? ''
}

function initialChunk(item: EvaluationCase): string | null {
  return item.referenceChunkIds[0] ?? item.response.rankedChunkIds?.[0] ?? null
}

const focusedContext = ref<number | null>(null)
function locateContext(index: number) {
  focusedContext.value = index
  document.getElementById('context-' + index)?.scrollIntoView({ block: 'center', behavior: 'smooth' })
}
let request = 0
async function load(): Promise<void> {
  const current = ++request
  focusedContext.value = null
  loading.value = true
  error.value = ''
  try {
    const next = await qualityApi.getBatch(batchId.value)
    if (current !== request) return
    batch.value = next
    const found = caseItem.value
    if (!found) {
      error.value = byAttempt.value ? '无法唯一定位该轮次的原始尝试，请返回实验核对快照。'
        : `批次 ${batchId.value} 中没有题目 ${routeId.value}`
      return
    }
    selectedChunkId.value = initialChunk(found)
  } catch (caught) {
    if (current !== request) return
    batch.value = null
    error.value = caught instanceof Error ? caught.message : '读取逐题明细失败'
  } finally {
    if (current === request) loading.value = false
  }
}

function answerBlockTone(item: EvaluationCase): string {
  if (item.state === 'error') return 'tone-error'
  if (isRefusalMismatch(item)) return 'tone-mismatch'
  if (item.state === 'refused') return 'tone-refused'
  return 'tone-answered'
}

function selectChunk(chunkId: string): void {
  selectedChunkId.value = chunkId
  void originalTextRef.value?.scrollToHighlight()
}

function goToCase(targetCaseId: string | null): void {
  if (!targetCaseId || !batch.value) return
  router.push({
    name: 'case-detail',
    params: { batchId: batch.value.batchId, caseId: targetCaseId },
    query: route.query,
  })
}

watch(
  [batchId, routeId, byAttempt],
  () => {
    void load()
  },
  { immediate: true },
)
</script>

<template>
  <div class="detail-view">
    <div class="detail-top">
      <div class="detail-top-left">
        <RouterLink :to="backLocation" class="back-link">
          <svg viewBox="0 0 16 16" aria-hidden="true">
            <path
              d="M10 3.5 5.5 8l4.5 4.5"
              fill="none"
              stroke="currentColor"
              stroke-linecap="round"
              stroke-linejoin="round"
              stroke-width="1.6"
            />
          </svg>
          {{ sourcePage === 'report' ? '返回调优报告' : sourcePage ? '返回对比实验' : '返回单轮汇总' }}
        </RouterLink>
        <span class="back-note">保留原批次与筛选条件</span>
      </div>

      <div v-if="batch && batch.cases.length > 1 && caseIndex >= 0" class="case-stepper">
        <button
          type="button"
          class="step-btn"
          :disabled="!prevCaseId"
          @click="goToCase(prevCaseId)"
        >
          上一题
        </button>
        <span class="step-counter">{{ caseIndex + 1 }} / {{ batch.cases.length }}</span>
        <button
          type="button"
          class="step-btn"
          :disabled="!nextCaseId"
          @click="goToCase(nextCaseId)"
        >
          下一题
        </button>
      </div>
    </div>

    <div v-if="loading" class="card loading-card" aria-live="polite">
      <span class="loading-dot" />
      正在读取逐题明细……
    </div>

    <div v-else-if="error" class="card error-card" role="alert">
      <strong>无法读取逐题明细</strong>
      <p>{{ error }}</p>
      <button type="button" class="btn btn-quiet" @click="load">刷新明细</button>
      <RouterLink :to="backLocation" class="btn btn-quiet">返回汇总</RouterLink>
    </div>

    <template v-else-if="caseItem && batch && evidence">
      <section class="detail-header-block">
        <div class="page-head">
          <div class="detail-title-row">
            <h1>{{ caseItem.caseId }}</h1>
            <CauseBadge v-if="failureCause" :cause="failureCause" />
            <span class="scenario-pill">{{ scenarioLabel(caseItem.scenario) }}</span>
            <span v-if="!caseItem.includeInSingleTurnSummary" class="excluded-chip">多轮单列</span>
          </div>
          <div class="head-badges">
            <StatusBadge
              :label="CASE_STATE_LABELS[caseItem.state]"
              :tone="caseStateTone(caseItem.state)"
              dot
            />
            <StatusBadge
              v-if="caseItem.expectedRefusal === true"
              label="预期拒答"
              tone="status-not-run"
            />
          </div>
        </div>

        <div class="case-meta" aria-label="单题运行元数据">
          <span><em>批次</em><strong>{{ batch.batchId }}</strong></span>
          <span><em>数据集</em><strong>{{ batch.datasetVersion }}</strong></span>
          <span><em>索引</em><strong>{{ caseItem.indexVersion }}</strong></span>
          <span><em>k</em><strong>{{ batch.k }}</strong></span>
          <span><em>请求</em><strong>{{ caseItem.response.requestId }}</strong></span>
          <span><em>阶段</em><strong>{{ caseItem.response.rankingStage }}</strong></span>
        </div>
      </section>

      <div v-if="alerts.length" class="alerts" aria-live="polite">
        <div v-for="alert in alerts" :key="alert.title" class="alert" :class="alert.tone">
          <span class="alert-icon" aria-hidden="true">!</span>
          <div>
            <strong>{{ alert.title }}</strong>
            <p>{{ alert.detail }}</p>
          </div>
        </div>
      </div>

      <!-- Zone 1: Core diagnosis (Left: Q&A comparison | Right: Retrieval & Generation verdicts) -->
      <section class="diagnosis-zone" aria-label="核心诊断区">
        <article class="card qa-card">
          <div class="section-head">
            <h2>题目对照</h2>
            <StatusBadge
              :label="CASE_STATE_LABELS[caseItem.state]"
              :tone="caseStateTone(caseItem.state)"
            />
          </div>

          <div class="qa-section qa-question-section">
            <span class="meta-label">问题</span>
            <p class="question-text">{{ caseItem.question }}</p>
          </div>

          <div class="qa-section qa-compare-block qa-ground-truth">
            <span class="compare-label label-gt">标准答案</span>
            <p class="compare-text">{{ caseItem.groundTruth }}</p>
          </div>

          <div
            class="qa-section qa-compare-block qa-actual-answer"
            :class="answerBlockTone(caseItem)"
          >
            <span class="compare-label label-answer">实际回答</span>
            <p
              v-if="caseItem.response.answer && caseItem.response.answer.trim()"
              class="compare-text"
            >
              {{ caseItem.response.answer }}
            </p>
            <p v-else class="compare-text empty-answer">本次未返回回答文本</p>

            <div class="qa-facts">
              <div v-if="caseItem.response.citations.length" class="citation-group">
                <span class="meta-label inline">引用</span>
                <button
                  v-for="citation in caseItem.response.citations"
                  :key="citation"
                  type="button"
                  class="citation-chip"
                  title="点击在原文中定位该引用块"
                  @click="selectChunk(citation)"
                >
                  {{ citation }}
                </button>
              </div>
              <span class="fact-item">
                预期意图：{{
                  caseItem.expectedRefusal === null
                    ? '未知'
                    : caseItem.expectedRefusal
                      ? '拒答'
                      : '可答'
                }}
              </span>
              <span class="fact-item">
                实际结果：{{
                  caseItem.actualRefusal
                    ? '拒答'
                    : caseItem.state === 'error'
                      ? '执行失败'
                      : caseItem.state === 'unsupported_multi_turn'
                        ? '未执行'
                        : '未拒答'
                }}
              </span>
            </div>
          </div>
          <AttemptHistory :key="caseItem.caseId" :batch-id="batchId" :case-id="caseId" />
        </article>

        <aside class="card verdict-card">
          <div class="verdict-section">
            <div class="section-head">
              <h2>命中与遗漏</h2>
              <span class="meta-label">先截断前 k 位再去重</span>
            </div>
            <div class="score-grid">
              <article
                v-for="item in retrievalItems"
                :key="item.key"
                class="score-tile"
                :class="metricStatusClass(item.metric)"
              >
                <div class="tile-head">
                  <span>{{ item.label }}</span>
                  <StatusBadge
                    :label="metricStatusLabel(item.metric)"
                    :tone="metricStatusClass(item.metric)"
                  />
                </div>
                <strong :class="{ 'is-numeric': item.metric.status === 'valid' }">
                  {{ valueDisplay(item.metric) }}
                </strong>
                <div class="tile-meta">
                  <span v-if="item.fraction !== '—'" class="fraction">{{ item.fraction }}</span>
                  <span>{{ item.note }}</span>
                </div>
              </article>
            </div>

            <div
              v-if="!retrievalNotApplicable && evidence.available && evidence.referenceIds.length"
              class="evidence-row"
            >
              <button
                v-for="chunkId in evidence.hitIds"
                :key="`hit-${chunkId}`"
                type="button"
                class="evidence-chip hit-chip"
                title="点击在原文中定位"
                @click="selectChunk(chunkId)"
              >
                命中块 {{ chunkId }}
              </button>
              <button
                v-for="chunkId in evidence.missedIds"
                :key="`miss-${chunkId}`"
                type="button"
                class="evidence-chip miss-chip"
                title="点击在原文中定位"
                @click="selectChunk(chunkId)"
              >
                遗漏块 {{ chunkId }}
              </button>
              <button
                v-for="chunkId in evidence.duplicateIds"
                :key="`dup-${chunkId}`"
                type="button"
                class="evidence-chip duplicate-chip"
                title="点击在原文中定位"
                @click="selectChunk(chunkId)"
              >
                重复块 {{ chunkId }}（不补位）
              </button>
            </div>
            <p v-else-if="caseItem.state === 'error'" class="inline-note">
              执行失败，检索指标未能完成。
            </p>
            <p v-else-if="caseItem.state === 'unsupported_multi_turn'" class="inline-note">
              当前接口暂不支持多轮，这道指代题单列展示，不计算单轮命中与遗漏。
            </p>
            <p v-else-if="retrievalNotApplicable && caseItem.expectedRefusal === true" class="inline-note">
              预期无证据拒答，检索指标不适用。
            </p>
            <p v-else-if="caseItem.expectedRefusal === null" class="inline-note">
              缺少预期回答意图，无法判断检索指标是否适用。
            </p>
            <p v-else-if="!evidence.available" class="inline-note">
              上游没有返回排名，无法判定命中与遗漏。
            </p>
          </div>

          <div class="verdict-section verdict-generation">
            <div class="section-head">
              <h2>回答质量</h2>
              <span class="meta-label">未评分 / 缺失不等于 0</span>
            </div>
            <div class="generation-grid">
              <article
                v-for="item in generationItems"
                :key="item.label"
                class="generation-tile"
                :class="metricStatusClass(item.metric)"
              >
                <div class="tile-head">
                  <span>{{ item.label }}</span>
                  <StatusBadge
                    :label="metricStatusLabel(item.metric)"
                    :tone="metricStatusClass(item.metric)"
                  />
                </div>
                <strong :class="{ 'is-numeric': item.metric.status === 'valid' }">
                  {{ valueDisplay(item.metric) }}
                </strong>
                <p v-if="generationNote(item.metric)" class="tile-meta">
                  {{ generationNote(item.metric) }}
                </p>
              </article>
            </div>
            <JudgePanel v-if="caseItem.judgment" :key="caseItem.caseId" :data="caseItem.judgment"
              :contexts="caseItem.response.generationContext" @locate="locateContext" @reload="load" />
          </div>
        </aside>
      </section>

      <!-- Zone 2: Unified Evidence Workspace (Left: Reference + Ranking + Context | Right: Sticky Original Text) -->
      <section class="evidence-workspace" aria-label="证据核查工作台">
        <div class="card evidence-bundle">
          <!-- Sub-section 1: Reference chunks -->
          <div class="bundle-section">
            <div class="section-head">
              <h2>参考块</h2>
              <span class="meta-label">
                {{ evidence.referenceIds.length ? `共 ${evidence.referenceIds.length} 个 · 点击条目回查原文` : '空参考集' }}
              </span>
            </div>
            <ul v-if="evidence.referenceIds.length" class="evidence-list">
              <li
                v-for="referenceId in evidence.referenceIds"
                :key="referenceId"
                class="chunk-card"
                :class="{ 'is-selected': selectedChunkId === referenceId }"
                @click="selectChunk(referenceId)"
              >
                <div class="item-head">
                  <div class="item-head-left">
                    <code>{{ referenceId }}</code>
                    <StatusBadge
                      :label="referenceLabel(referenceId)"
                      :tone="referenceTone(referenceId)"
                    />
                  </div>
                  <button
                    type="button"
                    class="text-button"
                    @click.stop="selectChunk(referenceId)"
                  >
                    回查原文
                  </button>
                </div>
                <p class="body-text">{{ chunkText(referenceId) }}</p>
              </li>
            </ul>
            <div v-else-if="caseItem.expectedRefusal === true" class="inline-empty">
              预期无证据拒答，无参考块（不适用）。
            </div>
            <div v-else class="inline-empty">参考块为空（数据异常）</div>
          </div>

          <!-- Sub-section 2: Ordered retrieval ranking -->
          <div class="bundle-section">
            <div class="section-head">
              <h2>有序检索排名</h2>
              <span class="meta-label">{{ rankingNote }}</span>
            </div>
            <ol v-if="evidence.rankedRows.length" class="evidence-list">
              <li
                v-for="row in evidence.rankedRows"
                :key="`${row.rank}-${row.id}`"
                class="ranking-row"
                :class="{ 'is-selected': selectedChunkId === row.id }"
                @click="selectChunk(row.id)"
              >
                <span class="rank-number">{{ row.rank }}</span>
                <div class="ranking-body">
                  <div class="item-head">
                    <div class="item-head-left">
                      <code>{{ row.id }}</code>
                      <span v-if="row.rank > batch.k" class="beyond-tag">超出 k（未计入）</span>
                      <StatusBadge
                        v-else-if="retrievalNotApplicable"
                        label="不适用"
                        tone="status-not-applicable"
                      />
                      <span v-else-if="row.duplicate" class="duplicate-tag">重复，不补位</span>
                      <StatusBadge
                        v-else
                        :label="row.hit ? '命中' : '未命中'"
                        :tone="rowTone(row.hit)"
                      />
                    </div>
                    <button
                      type="button"
                      class="text-button"
                      @click.stop="selectChunk(row.id)"
                    >
                      回查原文
                    </button>
                  </div>
                  <p class="body-text">{{ chunkText(row.id) }}</p>
                </div>
              </li>
            </ol>
            <div v-else class="inline-empty">{{ rankingEmptyText }}</div>
          </div>

          <!-- Sub-section 3: Generation context (retains .context-card selector for tests) -->
          <div class="bundle-section context-card">
            <div class="section-head">
              <h2>生成上下文</h2>
              <span class="meta-label">实际入模文本</span>
            </div>
            <div v-if="caseItem.response.generationContext?.length" class="context-list">
              <blockquote
                v-for="(line, index) in caseItem.response.generationContext"
                :key="index"
                :id="'context-' + index"
                :class="{ located: focusedContext === index }"
                class="context-line"
              >
                <span class="context-index">{{ String(index + 1).padStart(2, '0') }}</span>
                <p class="body-text">{{ line }}</p>
              </blockquote>
            </div>
            <div v-else class="inline-empty">
              <template v-if="caseItem.state === 'unsupported_multi_turn'">
                当前接口暂不支持多轮，不提供生成上下文。
              </template>
              <template v-else-if="caseItem.state === 'error'">
                问答执行失败，未产生生成上下文。
              </template>
              <template v-else>待补充上下文（忠实度暂不可评）。</template>
            </div>
          </div>
        </div>

        <div class="original-sticky-pane">
          <OriginalTextView
            ref="originalTextRef"
            :source-text="batch.sourceText"
            :source-file="batch.sourceFile"
            :selected-chunk-id="selectedChunkId"
            :selected-chunk-text="selectedChunk?.text ?? null"
          />
        </div>
      </section>
    </template>
  </div>
</template>

<style scoped>
/* Strict 3-tier typography scale:
 * Tier 1 (Headings / Question): 15px, weight 600, --ink
 * Tier 2 (Body text):           14px, weight 400, --ink-soft, line-height 1.7
 * Tier 3 (Labels / Metadata):   12px, weight 500, --subtle
 */
.detail-view {
  display: flex;
  flex-direction: column;
  gap: 16px;
}
.detail-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 12px;
}
.detail-top-left {
  display: flex;
  align-items: center;
  gap: 12px;
}
.back-link {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 6px 11px 6px 8px;
  border: 1px solid var(--line);
  border-radius: var(--radius-sm);
  background: var(--surface);
  color: var(--brand-dark);
  font-size: 12px;
  font-weight: 600;
  transition:
    border-color 140ms ease,
    background 140ms ease;
}
.back-link:hover {
  border-color: var(--brand-border);
  background: var(--brand-soft);
}
.back-link svg {
  width: 15px;
  height: 15px;
}
.back-note {
  color: var(--subtle);
  font-size: 12px;
}
.case-stepper {
  display: inline-flex;
  align-items: center;
  gap: 6px;
}
.step-btn {
  padding: 5px 11px;
  border: 1px solid var(--line-strong);
  border-radius: var(--radius-sm);
  background: var(--surface);
  color: var(--ink-soft);
  font-size: 12px;
  font-weight: 600;
  transition:
    border-color 140ms ease,
    background 140ms ease,
    color 140ms ease;
}
.step-btn:hover:not(:disabled) {
  border-color: var(--brand-border);
  background: var(--brand-soft);
  color: var(--brand-dark);
}
.step-btn:disabled {
  border-color: var(--line);
  background: var(--surface-soft);
  color: #94a3b8;
}
.step-counter {
  min-width: 44px;
  text-align: center;
  color: var(--subtle);
  font-family: var(--font-mono);
  font-size: 12px;
  font-weight: 600;
}
.detail-header-block {
  display: flex;
  flex-direction: column;
  gap: 10px;
}
.page-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 12px 20px;
}
.detail-title-row {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}
.page-head h1 {
  margin: 0;
  color: var(--ink);
  font-family: var(--font-mono);
  font-size: 22px;
  font-weight: 700;
  letter-spacing: -0.02em;
  line-height: 1.2;
}
.scenario-pill,
.excluded-chip {
  padding: 3px 9px;
  border: 1px solid var(--line);
  border-radius: 999px;
  background: var(--surface);
  color: var(--muted);
  font-size: 12px;
  font-weight: 500;
}
.head-badges {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}
.case-meta {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px 20px;
  padding: 9px 14px;
  border: 1px solid var(--line);
  border-radius: var(--radius);
  background: var(--surface-soft);
  font-size: 12px;
}
.case-meta > span {
  display: inline-flex;
  align-items: baseline;
  gap: 6px;
  color: var(--subtle);
}
.case-meta em {
  font-style: normal;
  font-weight: 500;
}
.case-meta strong {
  color: var(--ink-soft);
  font-family: var(--font-mono);
  font-size: 12px;
  font-weight: 600;
}
.alerts {
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.alert {
  display: flex;
  align-items: flex-start;
  gap: 10px;
  border: 1px solid;
  border-left-width: 3px;
  border-radius: var(--radius);
  padding: 10px 14px;
}
.alert-icon {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 18px;
  height: 18px;
  margin-top: 2px;
  flex: 0 0 auto;
  border-radius: 50%;
  background: var(--subtle);
  color: #fff;
  font-size: 11px;
  font-weight: 800;
}
.alert strong {
  display: block;
  font-size: 13px;
  font-weight: 600;
}
.alert p {
  margin: 2px 0 0;
  color: var(--ink-soft);
  font-size: 12px;
  line-height: 1.6;
}
.alert.status-pending {
  border-left-color: var(--tone-pending-dot);
}
.alert.status-pending strong {
  color: var(--tone-pending-fg);
}
.alert.status-pending .alert-icon {
  background: var(--tone-pending-dot);
}
.alert.status-unsupported {
  border-left-color: var(--tone-unsupported-dot);
}
.alert.status-unsupported strong {
  color: var(--tone-unsupported-fg);
}
.alert.status-unsupported .alert-icon {
  background: var(--tone-unsupported-dot);
}
.alert.status-missing {
  border-left-color: var(--tone-missing-dot);
}
.alert.status-missing strong {
  color: var(--tone-missing-fg);
}
.alert.status-missing .alert-icon {
  background: var(--tone-missing-dot);
}
.alert.status-scoring-failed {
  border-left-color: var(--tone-failed-dot);
}
.alert.status-scoring-failed strong {
  color: var(--tone-failed-fg);
}
.alert.status-scoring-failed .alert-icon {
  background: var(--tone-failed-dot);
}

/* Shared 3-tier typography classes */
.section-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 14px;
}
.section-head h2 {
  margin: 0;
  color: var(--ink);
  font-size: 15px;
  font-weight: 600;
}
.meta-label {
  display: block;
  color: var(--subtle);
  font-size: 12px;
  font-weight: 500;
}
.meta-label.inline {
  display: inline;
}
.body-text {
  margin: 0;
  color: var(--ink-soft);
  font-size: 14px;
  font-weight: 400;
  line-height: 1.7;
}

/* Zone 1: Core diagnosis (Q&A + Verdict) */
.diagnosis-zone {
  display: grid;
  grid-template-columns: minmax(0, 1.32fr) minmax(0, 1fr);
  gap: 16px;
  align-items: start;
}
.qa-card,
.verdict-card {
  padding: 20px 22px;
  display: flex;
  flex-direction: column;
}
.qa-section {
  padding: 12px 0;
}
.qa-question-section {
  padding-top: 0;
  padding-bottom: 14px;
}
.qa-section .meta-label {
  margin-bottom: 5px;
}
.question-text {
  margin: 0;
  color: var(--ink);
  font-size: 15px;
  font-weight: 600;
  line-height: 1.65;
}
.qa-compare-block {
  margin-top: 10px;
  padding: 12px 15px;
  border-top: 0;
  border-left: 3px solid var(--line-strong);
  border-radius: 0 var(--radius-sm) var(--radius-sm) 0;
}
.qa-ground-truth {
  border-left-color: var(--brand);
  background: #f1fafa;
}
.qa-actual-answer.tone-answered {
  border-left-color: var(--accent-blue);
  background: #f4f8ff;
}
.qa-actual-answer.tone-refused {
  border-left-color: var(--tone-na-dot);
  background: var(--surface-muted);
}
.qa-actual-answer.tone-mismatch {
  border-left-color: var(--tone-missing-dot);
  background: var(--tone-missing-bg);
}
.qa-actual-answer.tone-error {
  border-left-color: var(--tone-failed-dot);
  background: var(--tone-failed-bg);
}
.compare-label {
  display: inline-block;
  margin-bottom: 6px;
  font-size: 12px;
  font-weight: 600;
}
.label-gt {
  color: var(--brand-dark);
}
.qa-actual-answer.tone-answered .label-answer {
  color: var(--tone-not-run-fg);
}
.qa-actual-answer.tone-refused .label-answer {
  color: var(--muted);
}
.qa-actual-answer.tone-mismatch .label-answer {
  color: var(--tone-missing-fg);
}
.qa-actual-answer.tone-error .label-answer {
  color: var(--tone-failed-fg);
}
.compare-text {
  margin: 0;
  color: var(--ink);
  font-size: 14px;
  font-weight: 450;
  line-height: 1.72;
}
.empty-answer {
  color: var(--subtle);
}
.qa-facts {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px 16px;
  margin-top: 12px;
  padding-top: 10px;
  border-top: 1px solid var(--line);
  color: var(--subtle);
  font-size: 12px;
  font-weight: 500;
}
.citation-group {
  display: inline-flex;
  align-items: center;
  gap: 6px;
}
.citation-chip {
  border: 1px solid var(--accent-blue-border);
  border-radius: 5px;
  padding: 1px 7px;
  background: var(--accent-blue-soft);
  color: var(--tone-not-run-fg);
  font-family: var(--font-mono);
  font-size: 12px;
  font-weight: 600;
  transition: background 140ms ease;
}
.citation-chip:hover {
  background: #dbeafe;
}
.fact-item {
  white-space: nowrap;
}

.verdict-section + .verdict-section {
  margin-top: 18px;
  padding-top: 18px;
  border-top: 1px solid var(--line);
}
.score-grid,
.generation-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 10px;
}
.score-tile,
.generation-tile {
  border: 1px solid var(--line);
  border-left-width: 3px;
  border-radius: var(--radius);
  padding: 12px 14px;
  background: var(--surface-soft);
  color: var(--ink);
}
.score-tile.status-valid,
.generation-tile.status-valid {
  border-left-color: var(--tone-valid-dot);
  background: var(--surface-soft);
}
.score-tile.status-zero,
.generation-tile.status-zero {
  border-left-color: var(--tone-zero-dot);
  background: var(--surface-soft);
}
.score-tile.status-not-applicable,
.generation-tile.status-not-applicable {
  border-left-color: var(--tone-na-dot);
  background: var(--surface-soft);
}
.score-tile.status-missing,
.generation-tile.status-missing {
  border-left-color: var(--tone-missing-dot);
  background: var(--surface-soft);
}
.score-tile.status-scoring-failed,
.generation-tile.status-scoring-failed {
  border-left-color: var(--tone-failed-dot);
  background: var(--surface-soft);
}
.score-tile.status-not-run,
.generation-tile.status-not-run {
  border-left-color: var(--tone-not-run-dot);
  background: var(--surface-soft);
}
.score-tile.status-pending,
.generation-tile.status-pending {
  border-left-color: var(--tone-pending-dot);
  background: var(--surface-soft);
}
.score-tile.status-unsupported,
.generation-tile.status-unsupported {
  border-left-color: var(--tone-unsupported-dot);
  background: var(--surface-soft);
}
.tile-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  color: var(--muted);
  font-size: 12px;
  font-weight: 600;
}
.score-tile > strong,
.generation-tile > strong {
  display: block;
  margin: 8px 0 4px;
  color: var(--ink);
  font-size: 15px;
  font-weight: 600;
  line-height: 1.25;
}
.score-tile > strong.is-numeric,
.generation-tile > strong.is-numeric {
  font-family: var(--font-mono);
  font-size: 24px;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
  letter-spacing: -0.03em;
  line-height: 1.1;
}
.score-tile.status-zero > strong.is-numeric,
.generation-tile.status-zero > strong.is-numeric {
  color: var(--tone-zero-fg);
}
.tile-meta {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 4px 8px;
  margin: 0;
  color: var(--subtle);
  font-size: 12px;
  line-height: 1.5;
}
.tile-meta .fraction {
  font-family: var(--font-mono);
  color: var(--ink-soft);
  font-weight: 600;
}
.evidence-row {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-top: 12px;
}
.evidence-chip {
  border: 1px solid;
  border-radius: var(--radius-xs);
  padding: 4px 9px;
  font-size: 12px;
  font-weight: 600;
  transition:
    filter 140ms ease,
    transform 120ms ease;
}
.evidence-chip:hover {
  filter: brightness(0.95);
  transform: translateY(-0.5px);
}
.hit-chip {
  border-color: var(--tone-valid-border);
  background: var(--tone-valid-bg);
  color: var(--tone-valid-fg);
}
.miss-chip {
  border-color: var(--tone-zero-border);
  background: var(--tone-zero-bg);
  color: var(--tone-zero-fg);
}
.duplicate-chip {
  border-color: var(--line-strong);
  background: var(--surface-muted);
  color: var(--muted);
}
.inline-note,
.inline-empty {
  margin: 10px 0 0;
  border-radius: var(--radius-sm);
  padding: 10px 12px;
  background: var(--surface-soft);
  color: var(--subtle);
  font-size: 12px;
  line-height: 1.6;
}
.inline-empty {
  margin-top: 0;
}

/* Zone 2: Evidence Workspace (Left unified bundle + Right sticky original text) */
.evidence-workspace {
  display: grid;
  grid-template-columns: minmax(0, 1.08fr) minmax(0, 1fr);
  gap: 16px;
  align-items: start;
}
.evidence-bundle {
  padding: 20px 22px;
  display: flex;
  flex-direction: column;
}
.bundle-section + .bundle-section {
  margin-top: 20px;
  padding-top: 20px;
  border-top: 1px solid var(--line);
}
.evidence-list {
  margin: 0;
  padding: 0;
  list-style: none;
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.chunk-card,
.ranking-row {
  cursor: pointer;
  border: 1px solid var(--line);
  border-radius: var(--radius);
  padding: 12px 14px;
  background: var(--surface-soft);
  transition:
    border-color 140ms ease,
    background 140ms ease;
}
.chunk-card:hover,
.ranking-row:hover {
  border-color: var(--brand-border);
  background: var(--surface);
}
.chunk-card.is-selected,
.ranking-row.is-selected {
  border-color: var(--brand);
  background: var(--brand-soft);
}
.item-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  margin-bottom: 6px;
}
.item-head-left {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
}
.chunk-card code,
.ranking-row code {
  color: var(--brand-dark);
  font-family: var(--font-mono);
  font-size: 13px;
  font-weight: 700;
}
.text-button {
  border: 0;
  padding: 2px 6px;
  border-radius: 5px;
  color: var(--brand);
  background: transparent;
  font-size: 12px;
  font-weight: 600;
  white-space: nowrap;
}
.text-button:hover {
  background: rgba(13, 107, 112, 0.08);
  color: var(--brand-dark);
}
.ranking-row {
  display: flex;
  gap: 12px;
}
.rank-number {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 24px;
  height: 24px;
  margin-top: 1px;
  flex: 0 0 auto;
  border-radius: 6px;
  background: var(--surface);
  border: 1px solid var(--line-strong);
  color: var(--ink-soft);
  font-family: var(--font-mono);
  font-size: 12px;
  font-weight: 700;
}
.ranking-row.is-selected .rank-number {
  border-color: var(--brand-border);
  background: #fff;
  color: var(--brand-dark);
}
.ranking-body {
  flex: 1;
  min-width: 0;
}
.duplicate-tag,
.beyond-tag {
  font-size: 12px;
  font-weight: 500;
}
.duplicate-tag {
  color: var(--subtle);
}
.beyond-tag {
  color: var(--tone-zero-fg);
}
.context-list {
  display: flex;
  flex-direction: column;
}
.context-line.located { background: #fff4cd; outline: 4px solid #fff4cd; }
.context-line {
  margin: 0;
  display: flex;
  gap: 10px;
  padding: 10px 0;
  border-top: 1px solid var(--line);
}
.context-line:first-child {
  padding-top: 0;
  border-top: 0;
}
.context-line:last-child {
  padding-bottom: 0;
}
.context-index {
  color: var(--subtle);
  font-family: var(--font-mono);
  font-size: 12px;
  font-weight: 600;
  padding-top: 3px;
}
.original-sticky-pane {
  position: sticky;
  top: 74px;
}
.loading-card {
  min-height: 240px;
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 9px;
  color: var(--muted);
  font-size: 13px;
}
.loading-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: var(--brand);
  animation: pulse 1s ease-in-out infinite;
}
.error-card {
  border-color: var(--tone-failed-border);
  background: var(--tone-failed-bg);
  padding: 22px;
}
.error-card strong {
  color: var(--tone-failed-fg);
}
.error-card p {
  margin: 6px 0 16px;
  color: #7f1d1d;
  font-size: 13px;
}
@keyframes pulse {
  0%,
  100% {
    opacity: 0.3;
    transform: scale(0.85);
  }
  50% {
    opacity: 1;
    transform: scale(1);
  }
}
@media (max-width: 1120px) {
  .diagnosis-zone,
  .evidence-workspace {
    grid-template-columns: minmax(0, 1fr);
  }
  .original-sticky-pane {
    position: static;
  }
}
@media (max-width: 700px) {
  .score-grid,
  .generation-grid {
    grid-template-columns: 1fr;
  }
  .qa-card,
  .verdict-card,
  .evidence-bundle {
    padding: 16px;
  }
  .back-note {
    display: none;
  }
}
</style>
