<script setup lang="ts">
import { isRefusalMismatch } from '@/domain/summarize'
import { computed, ref, watch } from 'vue'
import { RouterLink, useRoute } from 'vue-router'
import { qualityApi } from '@/api'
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
import EmptyState from '@/components/EmptyState.vue'
import StatusBadge from '@/components/StatusBadge.vue'
import OriginalTextView from './OriginalTextView.vue'

const route = useRoute()
const batch = ref<EvaluationBatch | null>(null)
const loading = ref(true)
const error = ref('')
const selectedChunkId = ref<string | null>(null)

function routeParam(value: string | string[] | undefined): string {
  if (Array.isArray(value)) return value[0] ?? ''
  return value ?? ''
}

const batchId = computed(() => routeParam(route.params.batchId))
const caseId = computed(() => routeParam(route.params.caseId))
const caseItem = computed<EvaluationCase | null>(
  () => batch.value?.cases.find((item) => item.caseId === caseId.value) ?? null,
)
const evidence = computed<RetrievalEvidence | null>(() =>
  caseItem.value ? buildRetrievalEvidence(caseItem.value, batch.value?.k ?? 3) : null,
)
const backLocation = computed(() => buildListBackLocation(batchId.value))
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
  if (item.state === 'unsupported_multi_turn') return '多轮单列，不参与单轮'
  const metric = kind === 'recall' ? item.retrieval.recallAtK : item.retrieval.precisionAtK
  if (metric.status === 'not_applicable') return '不适用'
  if (metric.status === 'missing') return '排名数据缺失'
  if (metric.status === 'scoring_failed') return '评分失败'
  if (metric.status === 'not_run') return '缺少检索评分'
  if (!ev?.available) return '排名数据缺失'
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
  return `k = ${batch.value?.k ?? 3}`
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

async function load(): Promise<void> {
  loading.value = true
  error.value = ''
  try {
    const next = await qualityApi.getBatch(batchId.value)
    batch.value = next
    const found = next.cases.find((item) => item.caseId === caseId.value)
    if (!found) {
      error.value = `批次 ${batchId.value} 中没有题目 ${caseId.value}`
      return
    }
    selectedChunkId.value = initialChunk(found)
  } catch (caught) {
    batch.value = null
    error.value = caught instanceof Error ? caught.message : '读取逐题明细失败'
  } finally {
    loading.value = false
  }
}

function selectChunk(chunkId: string): void {
  selectedChunkId.value = chunkId
}

watch([batchId, caseId], () => {
  void load()
}, { immediate: true })
</script>

<template>
  <div class="detail-view">
    <div class="detail-top">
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
        返回单轮汇总
      </RouterLink>
      <span class="back-note">保留批次、场景、状态与搜索词</span>
    </div>

    <div v-if="loading" class="card loading-card" aria-live="polite">
      <span class="loading-dot" />
      正在读取逐题明细……
    </div>

    <div v-else-if="error" class="card error-card" role="alert">
      <strong>无法读取逐题明细</strong>
      <p>{{ error }}</p>
      <RouterLink :to="backLocation" class="btn btn-quiet">返回汇总</RouterLink>
    </div>

    <template v-else-if="caseItem && batch && evidence">
      <section class="page-head detail-head">
        <div>
          <p class="eyebrow">R1 · 逐题明细</p>
          <h1>逐题明细</h1>
          <p class="lede">
            {{ caseItem.caseId }} · {{ scenarioLabel(caseItem.scenario) }} · 批次 {{ batch.batchId }}
          </p>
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
          <span v-if="!caseItem.includeInSingleTurnSummary" class="excluded-chip">多轮单列</span>
        </div>
      </section>

      <div class="alerts" aria-live="polite">
        <div v-for="alert in alerts" :key="alert.title" class="alert" :class="alert.tone">
          <span class="alert-icon" aria-hidden="true">!</span>
          <div>
            <strong>{{ alert.title }}</strong>
            <p>{{ alert.detail }}</p>
          </div>
        </div>
      </div>

      <section class="card case-meta">
        <div>
          <span>批次号</span>
          <strong>{{ batch.batchId }}</strong>
        </div>
        <div>
          <span>数据集版本</span>
          <strong>{{ batch.datasetVersion }}</strong>
        </div>
        <div>
          <span>索引版本</span>
          <strong>{{ caseItem.indexVersion }}</strong>
        </div>
        <div>
          <span>k 值</span>
          <strong>{{ batch.k }}</strong>
        </div>
        <div>
          <span>请求编号</span>
          <strong>{{ caseItem.response.requestId }}</strong>
        </div>
        <div>
          <span>排名阶段</span>
          <strong>{{ caseItem.response.rankingStage }}</strong>
        </div>
      </section>

      <div class="detail-columns">
        <div class="detail-column">
          <section class="card qa-card">
            <div class="card-heading">
              <div>
                <span class="section-kicker">问题与回答</span>
                <h2>题目对照</h2>
              </div>
              <StatusBadge
                :label="CASE_STATE_LABELS[caseItem.state]"
                :tone="caseStateTone(caseItem.state)"
              />
            </div>
            <div class="qa-block">
              <span class="field-label">问题</span>
              <p class="question-text">{{ caseItem.question }}</p>
            </div>
            <div class="qa-block">
              <span class="field-label">标准答案</span>
              <p>{{ caseItem.groundTruth }}</p>
            </div>
            <div class="qa-block answer-block">
              <span class="field-label">实际回答</span>
              <p>{{ caseItem.response.answer }}</p>
              <div v-if="caseItem.response.citations.length" class="citation-row">
                <span class="citation-label">引用</span>
                <span v-for="citation in caseItem.response.citations" :key="citation" class="citation-chip">
                  {{ citation }}
                </span>
              </div>
              <div class="refusal-fact-row">
                <span>
                  预期意图：
                  {{
                    caseItem.expectedRefusal === null
                      ? '未知'
                      : caseItem.expectedRefusal
                        ? '拒答'
                        : '可答'
                  }}
                </span>
                <span>
                  实际结果：
                  {{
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
          </section>

          <section class="card score-card-section">
            <div class="card-heading">
              <div>
                <span class="section-kicker">检索得分</span>
                <h2>命中与遗漏</h2>
              </div>
              <span class="table-note">先截断前 k 位，再去重</span>
            </div>
            <div class="score-grid">
              <article
                v-for="item in retrievalItems"
                :key="item.key"
                class="score-tile"
                :class="metricStatusClass(item.metric)"
              >
                <div class="score-tile-head">
                  <span>{{ item.label }}</span>
                  <StatusBadge
                    :label="metricStatusLabel(item.metric)"
                    :tone="metricStatusClass(item.metric)"
                  />
                </div>
                <strong>{{ valueDisplay(item.metric) }}</strong>
                <div class="score-subline">
                  <span class="fraction">{{ item.fraction }}</span>
                  <span>{{ item.note }}</span>
                </div>
              </article>
            </div>
            <div v-if="!retrievalNotApplicable && evidence.available && evidence.referenceIds.length" class="evidence-row">
              <span
                v-for="chunkId in evidence.hitIds"
                :key="`hit-${chunkId}`"
                class="evidence-chip hit-chip"
              >
                命中块 {{ chunkId }}
              </span>
              <span
                v-for="chunkId in evidence.missedIds"
                :key="`miss-${chunkId}`"
                class="evidence-chip miss-chip"
              >
                遗漏块 {{ chunkId }}
              </span>
              <span
                v-for="chunkId in evidence.duplicateIds"
                :key="`dup-${chunkId}`"
                class="evidence-chip duplicate-chip"
              >
                重复块 {{ chunkId }}（不补位）
              </span>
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
            <p v-else-if="!evidence.available" class="inline-note">上游没有返回排名，无法判定命中与遗漏。</p>
          </section>

          <section class="card generation-section">
            <div class="card-heading">
              <div>
                <span class="section-kicker">生成评分</span>
                <h2>回答质量</h2>
              </div>
              <span class="table-note">未评分 / 缺失不等于 0</span>
            </div>
            <div class="generation-grid">
              <article
                v-for="item in generationItems"
                :key="item.label"
                class="generation-tile"
                :class="metricStatusClass(item.metric)"
              >
                <div class="generation-head">
                  <span>{{ item.label }}</span>
                  <StatusBadge
                    :label="metricStatusLabel(item.metric)"
                    :tone="metricStatusClass(item.metric)"
                  />
                </div>
                <strong>{{ valueDisplay(item.metric) }}</strong>
                <p>{{ generationNote(item.metric) }}</p>
              </article>
            </div>
          </section>
        </div>

        <div class="detail-column">
          <section class="card reference-card">
            <div class="card-heading">
              <div>
                <span class="section-kicker">证据对照</span>
                <h2>参考块</h2>
              </div>
              <span class="table-note">
                {{ evidence.referenceIds.length ? `共 ${evidence.referenceIds.length} 个` : '空参考集' }}
              </span>
            </div>
            <ul v-if="evidence.referenceIds.length" class="chunk-list">
              <li
                v-for="referenceId in evidence.referenceIds"
                :key="referenceId"
                class="chunk-card"
                :class="{ 'is-selected': selectedChunkId === referenceId }"
              >
                <div class="chunk-card-head">
                  <div class="chunk-id-line">
                    <code>{{ referenceId }}</code>
                    <StatusBadge
                      :label="referenceLabel(referenceId)"
                      :tone="referenceTone(referenceId)"
                    />
                  </div>
                  <button type="button" class="text-button" @click="selectChunk(referenceId)">
                    回查原文
                  </button>
                </div>
                <p>{{ chunkText(referenceId) }}</p>
              </li>
            </ul>
            <div v-else-if="caseItem.expectedRefusal === true" class="inline-empty">
              预期无证据拒答，无参考块（不适用）。
            </div>
            <div v-else class="inline-empty">参考块为空（数据异常）</div>
          </section>

          <section class="card ranking-card">
            <div class="card-heading">
              <div>
                <span class="section-kicker">检索跟踪</span>
                <h2>有序检索排名</h2>
              </div>
              <span class="table-note">{{ rankingNote }}</span>
            </div>
            <ol v-if="evidence.rankedRows.length" class="ranking-list">
              <li
                v-for="row in evidence.rankedRows"
                :key="`${row.rank}-${row.id}`"
                class="ranking-row"
                :class="{ 'is-selected': selectedChunkId === row.id }"
              >
                <span class="rank-number">{{ row.rank }}</span>
                <div class="ranking-body">
                  <div class="ranking-head">
                    <code>{{ row.id }}</code>
                    <span v-if="row.rank > batch.k" class="beyond-tag">超出 k（未计入）</span>
                    <StatusBadge v-else-if="retrievalNotApplicable" label="不适用" tone="status-not-applicable" />
                    <span v-else-if="row.duplicate" class="duplicate-tag">重复，不补位</span>
                    <StatusBadge
                      v-else
                      :label="row.hit ? '命中' : '未命中'"
                      :tone="rowTone(row.hit)"
                    />
                  </div>
                  <p>{{ chunkText(row.id) }}</p>
                  <button type="button" class="text-button" @click="selectChunk(row.id)">
                    回查原文
                  </button>
                </div>
              </li>
            </ol>
            <div v-else class="inline-empty">{{ rankingEmptyText }}</div>
          </section>

          <section class="card context-card">
            <div class="card-heading">
              <div>
                <span class="section-kicker">生成输入</span>
                <h2>生成上下文</h2>
              </div>
              <span class="table-note">实际入模文本</span>
            </div>
            <template v-if="caseItem.response.generationContext?.length">
              <blockquote
                v-for="(line, index) in caseItem.response.generationContext"
                :key="index"
                class="context-line"
              >
                <span>{{ String(index + 1).padStart(2, '0') }}</span>
                <p>{{ line }}</p>
              </blockquote>
            </template>
            <div v-else class="inline-empty">
              <template v-if="caseItem.state === 'unsupported_multi_turn'">
                当前接口暂不支持多轮，不提供生成上下文。
              </template>
              <template v-else-if="caseItem.state === 'error'">
                问答执行失败，未产生生成上下文。
              </template>
              <template v-else>待补充上下文（忠实度暂不可评）。</template>
            </div>
          </section>
        </div>
      </div>

      <OriginalTextView
        :source-text="batch.sourceText"
        :source-file="batch.sourceFile"
        :selected-chunk-id="selectedChunkId"
        :selected-chunk-text="selectedChunk?.text ?? null"
      />
    </template>
  </div>
</template>

<style scoped>
.detail-view {
  display: flex;
  flex-direction: column;
  gap: 18px;
}
.detail-top {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 2px;
}
.back-link {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  color: var(--brand);
  font-size: 12px;
  font-weight: 750;
}
.back-link svg {
  width: 15px;
  height: 15px;
}
.back-note {
  color: #98a2b3;
  font-size: 11px;
}
.page-head {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 20px;
  padding: 4px 2px 2px;
}
.eyebrow {
  margin: 0 0 8px;
  color: var(--brand);
  font-size: 11px;
  font-weight: 800;
  letter-spacing: 0.12em;
  text-transform: uppercase;
}
.page-head h1 {
  margin: 0;
  color: var(--ink);
  font-size: clamp(28px, 3vw, 38px);
  letter-spacing: -0.04em;
  line-height: 1.1;
}
.lede {
  margin: 10px 0 0;
  color: var(--muted);
  font-size: 13px;
}
.head-badges {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
  justify-content: flex-end;
}
.excluded-chip {
  border: 1px solid #d0d5dd;
  border-radius: 999px;
  padding: 3px 8px;
  background: #f7f8fa;
  color: #475467;
  font-size: 10px;
  font-weight: 700;
}
.alerts {
  display: flex;
  flex-direction: column;
  gap: 9px;
}
.alert {
  display: flex;
  align-items: flex-start;
  gap: 10px;
  border: 1px solid;
  border-radius: 11px;
  padding: 11px 14px;
}
.alert-icon {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 18px;
  height: 18px;
  flex: 0 0 auto;
  border-radius: 50%;
  background: #667085;
  color: #fff;
  font-size: 11px;
  font-weight: 800;
}
.alert strong {
  display: block;
  font-size: 12px;
}
.alert p {
  margin: 3px 0 0;
  color: #475467;
  font-size: 11px;
  line-height: 1.65;
}
.alert.status-pending strong {
  color: #7a2e9e;
}
.alert.status-pending .alert-icon {
  background: #7a2e9e;
}
.alert.status-unsupported strong {
  color: #475467;
}
.alert.status-unsupported .alert-icon {
  background: #667085;
}
.alert.status-missing strong {
  color: #9a4b00;
}
.alert.status-missing .alert-icon {
  background: #dd6b20;
}
.alert.status-scoring-failed strong {
  color: #b42318;
}
.alert.status-scoring-failed .alert-icon {
  background: #d92d20;
}
.case-meta {
  display: grid;
  grid-template-columns: repeat(6, minmax(0, 1fr));
  gap: 12px;
  padding: 16px 20px;
}
.case-meta > div {
  display: flex;
  flex-direction: column;
  gap: 4px;
  min-width: 0;
}
.case-meta span {
  color: #8b97a8;
  font-size: 10px;
  font-weight: 650;
}
.case-meta strong {
  overflow: hidden;
  color: #344054;
  font-size: 12px;
  font-weight: 650;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.detail-columns {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1.03fr);
  gap: 16px;
  align-items: start;
}
.detail-column {
  display: flex;
  flex-direction: column;
  gap: 16px;
  min-width: 0;
}
.card-heading {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 14px;
  margin-bottom: 14px;
}
.section-kicker {
  color: #7c8999;
  font-size: 10px;
  font-weight: 800;
  letter-spacing: 0.11em;
  text-transform: uppercase;
}
.card-heading h2 {
  margin: 4px 0 0;
  color: var(--ink);
  font-size: 16px;
  letter-spacing: -0.01em;
}
.table-note {
  color: #98a2b3;
  font-size: 10px;
  white-space: nowrap;
}
.qa-card,
.score-card-section,
.generation-section,
.reference-card,
.ranking-card,
.context-card {
  padding: 20px 22px;
}
.qa-block {
  padding: 13px 0;
  border-top: 1px solid var(--line);
}
.qa-block:first-of-type {
  padding-top: 2px;
  border-top: 0;
}
.field-label {
  display: block;
  margin-bottom: 5px;
  color: #98a2b3;
  font-size: 10px;
  font-weight: 750;
  letter-spacing: 0.05em;
}
.qa-block p {
  margin: 0;
  color: #344054;
  font-size: 13px;
  line-height: 1.75;
}
.qa-block .question-text {
  color: var(--ink);
  font-size: 15px;
  font-weight: 650;
  line-height: 1.65;
}
.answer-block {
  margin: 12px 0 0;
  border-top: 1px dashed #e1e8ef;
  border-radius: 10px;
  padding: 14px;
  background: #fafcfd;
}
.citation-row {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px;
  margin-top: 10px;
}
.citation-label {
  color: #98a2b3;
  font-size: 10px;
  font-weight: 700;
}
.citation-chip {
  border: 1px solid #c7d7ea;
  border-radius: 5px;
  padding: 2px 6px;
  background: #f5f9ff;
  color: #2457a6;
  font-family: var(--font-mono);
  font-size: 10px;
  font-weight: 700;
}
.refusal-fact-row {
  display: flex;
  flex-wrap: wrap;
  gap: 6px 14px;
  margin-top: 12px;
  padding-top: 10px;
  border-top: 1px dashed #dce4ed;
  color: #667085;
  font-size: 10px;
}
.refusal-fact-row span {
  white-space: nowrap;
}
.score-grid,
.generation-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 12px;
}
.score-tile,
.generation-tile {
  border: 1px solid;
  border-radius: 12px;
  padding: 14px;
}
.score-tile-head,
.generation-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  color: #475467;
  font-size: 11px;
  font-weight: 750;
}
.score-tile > strong,
.generation-tile > strong {
  display: block;
  margin: 12px 0 7px;
  color: var(--ink);
  font-size: 27px;
  font-variant-numeric: tabular-nums;
  letter-spacing: -0.04em;
  line-height: 1;
}
.score-subline {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px 8px;
  color: #7b8797;
  font-size: 10px;
}
.score-subline .fraction {
  color: #344054;
  font-weight: 750;
}
.evidence-row {
  display: flex;
  flex-wrap: wrap;
  gap: 7px;
  margin-top: 13px;
}
.evidence-chip {
  border: 1px solid;
  border-radius: 7px;
  padding: 4px 8px;
  font-size: 10px;
  font-weight: 750;
}
.hit-chip {
  border-color: #b8e2c6;
  background: #edf9f1;
  color: #157347;
}
.miss-chip {
  border-color: #f0d18c;
  background: #fff8e8;
  color: #a15c00;
}
.duplicate-chip {
  border-color: #d8dde6;
  background: #f7f8fa;
  color: #667085;
}
.inline-note,
.inline-empty {
  margin: 12px 0 0;
  border-radius: 9px;
  padding: 12px;
  background: #fafcfd;
  color: #7b8797;
  font-size: 11px;
  line-height: 1.65;
}
.generation-tile {
  min-height: 128px;
}
.generation-tile p {
  margin: 0;
  color: #7b8797;
  font-size: 10px;
  line-height: 1.6;
}
.generation-tile > strong {
  font-size: 18px;
  letter-spacing: -0.02em;
}
.chunk-list,
.ranking-list {
  margin: 0;
  padding: 0;
  list-style: none;
}
.chunk-list {
  display: flex;
  flex-direction: column;
  gap: 10px;
}
.chunk-card {
  border: 1px solid #e3e9f0;
  border-radius: 11px;
  padding: 12px 13px;
  background: #fcfdfe;
  transition: border-color 140ms ease, background 140ms ease;
}
.chunk-card.is-selected {
  border-color: #9fcdd0;
  background: #f4fbfb;
}
.chunk-card-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}
.chunk-id-line {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 7px;
}
.chunk-card code,
.ranking-row code {
  color: var(--brand-dark);
  font-family: var(--font-mono);
  font-size: 12px;
  font-weight: 800;
}
.chunk-card p {
  margin: 8px 0 0;
  color: #475467;
  font-size: 12px;
  line-height: 1.7;
}
.text-button {
  border: 0;
  padding: 0;
  color: var(--brand);
  background: transparent;
  font-size: 11px;
  font-weight: 700;
  white-space: nowrap;
}
.text-button:hover {
  text-decoration: underline;
}
.ranking-list {
  display: flex;
  flex-direction: column;
  gap: 9px;
}
.ranking-row {
  display: flex;
  gap: 11px;
  border: 1px solid #e3e9f0;
  border-radius: 11px;
  padding: 11px 12px;
  background: #fcfdfe;
}
.ranking-row.is-selected {
  border-color: #9fcdd0;
  background: #f4fbfb;
}
.rank-number {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 26px;
  height: 26px;
  flex: 0 0 auto;
  border-radius: 8px;
  background: #eef5f6;
  color: var(--brand-dark);
  font-family: var(--font-mono);
  font-size: 11px;
  font-weight: 800;
}
.ranking-body {
  flex: 1;
  min-width: 0;
}
.ranking-head {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 7px;
}
.duplicate-tag,
.beyond-tag {
  color: #98a2b3;
  font-size: 10px;
}
.beyond-tag {
  color: #b54708;
}
.ranking-body p {
  margin: 7px 0 5px;
  color: #475467;
  font-size: 11px;
  line-height: 1.65;
}
.context-card blockquote {
  margin: 0;
  display: flex;
  gap: 10px;
  padding: 11px 0;
  border-top: 1px solid var(--line);
}
.context-card blockquote:first-of-type {
  padding-top: 0;
  border-top: 0;
}
.context-card blockquote span {
  color: #98a2b3;
  font-family: var(--font-mono);
  font-size: 10px;
  font-weight: 700;
}
.context-card blockquote p {
  margin: 0;
  color: #475467;
  font-size: 12px;
  line-height: 1.7;
}
.loading-card {
  min-height: 260px;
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
  border-color: #f3c1bc;
  background: #fff8f7;
  padding: 24px;
}
.error-card strong {
  color: #b42318;
}
.error-card p {
  margin: 6px 0 16px;
  color: #7a271a;
  font-size: 12px;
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
@media (max-width: 1080px) {
  .detail-columns {
    grid-template-columns: 1fr;
  }
  .case-meta {
    grid-template-columns: repeat(3, minmax(0, 1fr));
  }
}
@media (max-width: 700px) {
  .page-head {
    align-items: flex-start;
    flex-direction: column;
  }
  .head-badges {
    justify-content: flex-start;
  }
  .case-meta {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
  .score-grid,
  .generation-grid {
    grid-template-columns: 1fr;
  }
  .qa-card,
  .score-card-section,
  .generation-section,
  .reference-card,
  .ranking-card,
  .context-card {
    padding: 16px;
  }
  .back-link {
    font-size: 11px;
  }
  .back-note {
    display: none;
  }
}
</style>
