<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import type { LocationQueryValue } from 'vue-router'
import { dataSourceLabel, qualityApi } from '@/api'
import { CHART_COLORS } from '@/charts/chartTheme'
import ComparisonCharts from '@/charts/ComparisonCharts.vue'
import RetryRun from '@/components/RetryRun.vue'
import BusinessMetrics from '@/components/BusinessMetrics.vue'
import { countUnscoredMetrics, filterCases, scenarioGroup, summarizeCases } from '@/domain/summarize'
import { CASE_STATE_LABELS, scenarioLabel } from '@/domain/metrics'
import type { BatchMeta, CaseFilters, EvaluationBatch, MetricSummary } from '@/domain/types'
import CaseTable from '@/components/CaseTable.vue'
import EmptyState from '@/components/EmptyState.vue'
import MetricTable from '@/components/MetricTable.vue'
import RetrievalBarChart from '@/charts/RetrievalBarChart.vue'
import StatusBadge from '@/components/StatusBadge.vue'
import { rememberListQuery } from '@/composables/listContext'

const route = useRoute()
const router = useRouter()

const batches = ref<BatchMeta[]>([])
const batch = ref<EvaluationBatch | null>(null)
const loading = ref(true)
const error = ref('')
const casesSectionEl = ref<HTMLElement | null>(null)

function queryValue(value: LocationQueryValue | LocationQueryValue[] | undefined): string {
  if (Array.isArray(value)) return value[0] ?? ''
  return value ?? ''
}

const selectedBatchId = computed(() => queryValue(route.query.batch))
const filters = computed<CaseFilters>(() => ({
  scenario: queryValue(route.query.scenario) || 'all',
  status: queryValue(route.query.status) || 'all',
  refusal: queryValue(route.query.refusal) || 'all',
  context: queryValue(route.query.context) || 'all',
  quality: queryValue(route.query.quality) || 'all',
  query: queryValue(route.query.q),
}))

function updateQuery(patch: Record<string, string | undefined>): void {
  const next: Record<string, string> = {}
  for (const [key, value] of Object.entries(route.query)) {
    const text = queryValue(value)
    if (text) next[key] = text
  }
  for (const [key, value] of Object.entries(patch)) {
    if (value) next[key] = value
    else delete next[key]
  }
  router.replace({ path: '/', query: next })
}

const scenarioFilter = computed({
  get: () => filters.value.scenario,
  set: (value: string) => updateQuery({ scenario: value === 'all' ? undefined : value }),
})
const statusFilter = computed({
  get: () => filters.value.status,
  set: (value: string) => updateQuery({ status: value === 'all' ? undefined : value }),
})
const refusalFilter = computed({
  get: () => filters.value.refusal,
  set: (value: string) => updateQuery({ refusal: value === 'all' ? undefined : value }),
})
const contextFilter = computed({
  get: () => filters.value.context,
  set: (value: string) => updateQuery({ context: value === 'all' ? undefined : value }),
})
const qualityFilter = computed({
  get: () => filters.value.quality,
  set: (value: string) => updateQuery({ quality: value === 'all' ? undefined : value }),
})
const searchFilter = computed({
  get: () => filters.value.query,
  set: (value: string) => updateQuery({ q: value.trim() ? value : undefined }),
})

const filteredCases = computed(() => filterCases(batch.value?.cases ?? [], filters.value))
const summary = computed(() => summarizeCases(filteredCases.value, batch.value?.k ?? 3))
const scenarios = computed(() => [...new Set((batch.value?.cases ?? []).map((item) => scenarioGroup(item.scenario)))])
const hasActiveFilters = computed(
  () =>
    filters.value.scenario !== 'all' ||
    filters.value.status !== 'all' ||
    filters.value.refusal !== 'all' ||
    filters.value.context !== 'all' ||
    filters.value.quality !== 'all' ||
    Boolean(filters.value.query),
)
const chartPoints = computed(() => {
  const points: Array<{ key: string; label: string; value: number; color: string }> = []
  if (summary.value.retrieval.recallAtK.average !== null) {
    points.push({
      key: 'recall',
      label: summary.value.retrieval.recallAtK.label,
      value: summary.value.retrieval.recallAtK.average,
      color: CHART_COLORS.recall,
    })
  }
  if (summary.value.retrieval.precisionAtK.average !== null) {
    points.push({
      key: 'precision',
      label: summary.value.retrieval.precisionAtK.label,
      value: summary.value.retrieval.precisionAtK.average,
      color: CHART_COLORS.precision,
    })
  }
  return points
})
const unscoredCount = computed(() => countUnscoredMetrics(summary.value))
const includedCaseCount = computed(() => summary.value.includedCases)
const excludedCaseCount = computed(() => summary.value.excludedCases)

function kpiClass(metric: MetricSummary): string {
  if (metric.average === null) return 'is-no-data'
  if (metric.average === 0) return 'is-zero'
  return ''
}

function applyQuickFilter(patch: Record<string, string | undefined>): void {
  updateQuery({
    ...patch,
  })
  if (casesSectionEl.value && typeof casesSectionEl.value.scrollIntoView === 'function') {
    casesSectionEl.value.scrollIntoView({ behavior: 'smooth', block: 'start' })
  }
}

let request = 0
async function loadBatch(batchId: string, refresh = false): Promise<void> {
  const current = ++request
  loading.value = !refresh
  error.value = ''
  try {
    if (!batchId || !batches.value.length) {
      const items = await qualityApi.listBatches()
      if (current !== request) return
      batches.value = items
      if (!batchId) {
        if (!items.length) throw new Error('没有可用批次')
        // 路由更新后由下方 watch 加载详情，保留已有筛选条件。
        await router.replace({ path: '/', query: { ...route.query, batch: items[0].batchId } })
        return
      }
    }
    const result = await qualityApi.getBatch(batchId)
    if (current === request) batch.value = result
  } catch (caught) {
    if (current !== request) return
    error.value = caught instanceof Error ? caught.message : '读取批次失败'
    batch.value = null
  } finally {
    if (current === request) loading.value = false
  }
}

function onBatchChange(event: Event): void {
  router.replace({ path: '/', query: { batch: (event.target as HTMLSelectElement).value } })
}

function clearFilters(): void {
  updateQuery({
    scenario: undefined,
    status: undefined,
    refusal: undefined,
    context: undefined,
    quality: undefined,
    q: undefined,
  })
}

function openCase(caseId: string): void {
  if (!batch.value) return
  rememberListQuery({ ...route.query, batch: batch.value.batchId })
  router.push({
    name: 'case-detail',
    params: { batchId: batch.value.batchId, caseId },
  })
}

watch(
  selectedBatchId,
  (batchId) => {
    void loadBatch(batchId)
  },
  { immediate: true },
)
</script>

<template>
  <div class="summary-view">
    <section class="page-head">
      <div class="page-head-copy">
        <h1>单轮汇总</h1>
        <p class="lede">对比检索与回答质量，按场景追查低分题的证据。</p>
      </div>
      <div class="head-actions">
        <label class="batch-picker" for="batch-select">
          <span>评估批次</span>
          <select id="batch-select" :value="selectedBatchId" @change="onBatchChange">
            <option v-if="selectedBatchId && !batches.some(b => b.batchId === selectedBatchId)" :value="selectedBatchId">
              {{ selectedBatchId }}
            </option>
            <option v-for="item in batches" :key="item.batchId" :value="item.batchId">
              {{ item.title }} · {{ item.batchId }}
            </option>
          </select>
        </label>
      </div>
    </section>

    <div v-if="error" class="card error-card" role="alert">
      <strong>无法读取评估数据</strong>
      <p>{{ error }}</p>
      <button type="button" class="btn btn-quiet" @click="loadBatch(selectedBatchId)">刷新批次</button>
    </div>

    <template v-else-if="batch && !loading">
      <section class="card batch-card">
        <div class="batch-title-row">
          <div class="batch-heading">
            <h2>{{ batch.title }}</h2>
            <p v-if="batch.description" class="batch-description">{{ batch.description }}</p>
          </div>
          <StatusBadge :label="dataSourceLabel" tone="status-not-applicable" />
        </div>

        <div class="batch-context-row">
          <div class="meta-inline" aria-label="批次元数据">
            <span><em>批次</em><strong class="mono">{{ batch.batchId }}</strong></span>
            <span><em>数据集</em><strong class="mono">{{ batch.datasetVersion }}</strong></span>
            <span><em>索引</em><strong class="mono">{{ batch.indexVersion }}</strong></span>
            <span><em>k</em><strong class="mono">{{ batch.k }}</strong></span>
            <span><em>题目</em><strong class="mono">{{ filteredCases.length }} / {{ batch.cases.length }}</strong></span>
            <span class="meta-included">单轮纳入 {{ includedCaseCount }} 题</span>
          </div>

          <div
            v-if="excludedCaseCount > 0 || summary.pendingContextCases > 0 || summary.dataAnomalyCases > 0"
            class="quick-alerts"
            aria-label="快捷异常筛选"
          >
            <button
              v-if="excludedCaseCount > 0"
              type="button"
              class="quick-chip chip-unsupported"
              title="点击筛选多轮单列题目"
              @click="applyQuickFilter({ status: 'unsupported_multi_turn' })"
            >
              多轮单列 {{ excludedCaseCount }} 题
            </button>
            <button
              v-if="summary.pendingContextCases > 0"
              type="button"
              class="quick-chip chip-pending"
              title="点击筛选待补充上下文题目"
              @click="applyQuickFilter({ context: 'pending' })"
            >
              上下文待补充 {{ summary.pendingContextCases }} 题
            </button>
            <span v-if="summary.dataAnomalyCases > 0" class="quick-chip chip-warning">
              标注异常 {{ summary.dataAnomalyCases }} 题
            </span>
          </div>
        </div>
      </section>

      <RetryRun :key="batch.batchId" :id="batch.batchId" :failures="batch.cases.filter(c => c.finalFailed).length"
        :refresh="() => loadBatch(selectedBatchId, true)" />
      <div
        class="scope-banner"
        :class="{ 'is-filtered': hasActiveFilters }"
        role="status"
      >
        <span class="scope-tag">{{ hasActiveFilters ? '当前筛选子集' : '整批汇总' }}</span>
        <span v-if="hasActiveFilters" class="scope-desc">
          以下 KPI 与图表仅统计当前筛选出的 {{ filteredCases.length }} 题，不代表整批总分。
        </span>
        <span v-else class="scope-desc">未筛选，汇总口径与后端批次 metrics 一致。</span>
        <button
          v-if="hasActiveFilters"
          type="button"
          class="scope-reset"
          @click="clearFilters"
        >
          恢复整批
        </button>
      </div>

      <!-- DOM order preserved for test assertions; CSS grid elevates Recall/Precision as L1 hero cards -->
      <section class="kpi-grid" aria-label="当前筛选的指标概览">
        <article class="kpi-card kpi-slot-valid">
          <div class="kpi-compact-head">
            <span class="kpi-label">单轮有效题</span>
            <small>检索双指标均有效</small>
          </div>
          <strong class="kpi-value">{{ summary.retrieval.validCaseCount }}</strong>
        </article>

        <article class="kpi-card kpi-hero kpi-primary-recall kpi-slot-recall">
          <div class="kpi-hero-top">
            <span class="kpi-label">{{ summary.retrieval.recallAtK.label }} 均值</span>
            <span class="kpi-scale-tag">0–1</span>
          </div>
          <strong class="kpi-value" :class="kpiClass(summary.retrieval.recallAtK)">
            {{ summary.retrieval.recallAtK.valueLabel }}
          </strong>
          <small>有效题均值 · 找全证据能力</small>
        </article>

        <article class="kpi-card kpi-hero kpi-primary-precision kpi-slot-precision">
          <div class="kpi-hero-top">
            <span class="kpi-label">{{ summary.retrieval.precisionAtK.label }} 均值</span>
            <span class="kpi-scale-tag">0–1</span>
          </div>
          <strong class="kpi-value" :class="kpiClass(summary.retrieval.precisionAtK)">
            {{ summary.retrieval.precisionAtK.valueLabel }}
          </strong>
          <small>有效题均值 · 前 k 位命中纯度</small>
        </article>

        <article class="kpi-card kpi-slot-unscored">
          <div class="kpi-compact-head">
            <span class="kpi-label">未评分指标</span>
            <small>Faithfulness / Relevancy</small>
          </div>
          <strong class="kpi-value">{{ unscoredCount }}</strong>
        </article>

        <article
          class="kpi-card kpi-slot-actual"
          :class="{ 'is-actionable': summary.actualRefusalCases > 0 }"
          :title="summary.actualRefusalCases > 0 ? '点击筛选实际拒答题目' : undefined"
          @click="summary.actualRefusalCases > 0 && applyQuickFilter({ refusal: 'actual' })"
        >
          <div class="kpi-compact-head">
            <span class="kpi-label">实际拒答</span>
            <small>模型实际返回拒答</small>
          </div>
          <strong class="kpi-value">{{ summary.actualRefusalCases }}</strong>
        </article>

        <article
          class="kpi-card kpi-slot-expected"
          :class="{ 'is-actionable': summary.expectedRefusalCases > 0 }"
          :title="summary.expectedRefusalCases > 0 ? '点击筛选预期拒答题目' : undefined"
          @click="summary.expectedRefusalCases > 0 && applyQuickFilter({ refusal: 'expected' })"
        >
          <div class="kpi-compact-head">
            <span class="kpi-label">预期拒答</span>
            <small>题目标注无证据拒答</small>
          </div>
          <strong class="kpi-value">{{ summary.expectedRefusalCases }}</strong>
        </article>
      </section>

      <BusinessMetrics v-if="batch.cases.some(c => c.business !== undefined)" :cases="filteredCases" />
      <ComparisonCharts :metrics="summary.metrics" :cases="filteredCases" :k="batch.k"
        :selected="scenarioFilter" @select="scenarioFilter = $event" />
      <div class="overview-grid">
        <section class="card chart-card">
          <div class="card-heading">
            <div>
              <span class="section-kicker">检索表现</span>
              <h2>有效指标均值</h2>
            </div>
            <span class="axis-note">0–1 统一刻度</span>
          </div>
          <div class="chart-stage">
            <RetrievalBarChart :points="chartPoints" />
          </div>
        </section>

        <section class="card metrics-card">
          <div class="card-heading">
            <div>
              <span class="section-kicker">五态与过渡态</span>
              <h2>指标状态计数</h2>
            </div>
            <span class="table-note">有效数包含有效零分</span>
          </div>
          <MetricTable :metrics="summary.metrics" />
          <div class="status-legend" aria-label="状态图例">
            <span><i class="legend-dot status-valid" />有效</span>
            <span><i class="legend-dot status-zero" />有效零分</span>
            <span><i class="legend-dot status-not-applicable" />不适用</span>
            <span><i class="legend-dot status-missing" />数据缺失</span>
            <span><i class="legend-dot status-scoring-failed" />评分失败</span>
            <span><i class="legend-dot status-not-run" />未评分</span>
            <span><i class="legend-dot status-pending" />待补充上下文</span>
            <span><i class="legend-dot status-unsupported" />暂不支持多轮</span>
          </div>
        </section>
      </div>

      <section id="cases" ref="casesSectionEl" class="card cases-card">
        <div class="card-heading cases-heading">
          <div>
            <span class="section-kicker">单题下钻</span>
            <h2>逐题列表</h2>
          </div>
          <span class="list-note">
            共 {{ filteredCases.length }} / {{ batch.cases.length }} 题
            <template v-if="hasActiveFilters"> · 已筛选</template>
          </span>
        </div>

        <div class="filter-bar">
          <label class="filter-field">
            <span>场景</span>
            <select v-model="scenarioFilter">
              <option value="all">全部场景</option>
              <option v-for="scenario in scenarios" :key="scenario" :value="scenario">
                {{ scenarioLabel(scenario) }}
              </option>
            </select>
          </label>
          <label class="filter-field">
            <span>实际状态</span>
            <select v-model="statusFilter">
              <option value="all">全部实际状态</option>
              <option value="answered">{{ CASE_STATE_LABELS.answered }}</option>
              <option value="refused">{{ CASE_STATE_LABELS.refused }}</option>
              <option value="error">{{ CASE_STATE_LABELS.error }}</option>
              <option value="unsupported_multi_turn">
                {{ CASE_STATE_LABELS.unsupported_multi_turn }}
              </option>
            </select>
          </label>
          <label class="filter-field">
            <span>拒答口径</span>
            <select v-model="refusalFilter">
              <option value="all">不限</option>
              <option value="expected">预期拒答</option>
              <option value="actual">实际拒答</option>
              <option value="mismatch">预期与实际不一致</option>
            </select>
          </label>
          <label class="filter-field">
            <span>上下文</span>
            <select v-model="contextFilter">
              <option value="all">不限</option>
              <option value="pending">待补充上下文</option>
            </select>
          </label>
          <label class="filter-field">
            <span>质量筛选</span>
            <select v-model="qualityFilter" aria-label="质量筛选">
              <option value="all">全部分值</option>
              <option value="low">低分 · 任一有效分 &lt; 0.5</option>
              <option value="failed">执行或评分失败</option>
            </select>
          </label>
          <label class="filter-field filter-search">
            <span>搜索</span>
            <input v-model="searchFilter" type="search" placeholder="题号、问题或标准答案" />
          </label>
          <button
            type="button"
            class="btn btn-quiet"
            :disabled="!hasActiveFilters"
            @click="clearFilters"
          >
            清除筛选
          </button>
        </div>

        <CaseTable v-if="filteredCases.length" :cases="filteredCases" :k="batch.k" @open="openCase" />
        <EmptyState
          v-else
          title="当前筛选没有题目"
          description="调整场景、实际状态、拒答口径、上下文或搜索词，也可以切换到另一个批次查看状态样例。"
        />
      </section>
    </template>

    <div v-else-if="loading" class="card loading-card" aria-live="polite">
      <span class="loading-dot" />
      正在读取{{ dataSourceLabel }}……
    </div>
  </div>
</template>

<style scoped>
.summary-view {
  display: flex;
  flex-direction: column;
  gap: 14px;
}
.page-head {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 20px;
  padding: 2px 0;
}
.page-head h1 {
  margin: 0;
  color: var(--ink);
  font-size: clamp(22px, 2.2vw, 26px);
  font-weight: 700;
  letter-spacing: -0.03em;
  line-height: 1.2;
}
.lede {
  margin: 3px 0 0;
  color: var(--muted);
  font-size: 13px;
}
.head-actions {
  flex: 0 0 auto;
}
.batch-picker {
  display: flex;
  align-items: center;
  gap: 10px;
  color: var(--muted);
  font-size: 12px;
  font-weight: 600;
}
.batch-picker select {
  min-width: 300px;
  max-width: min(480px, 100%);
  min-height: 36px;
  height: auto;
  border: 1px solid var(--line-strong);
  border-radius: var(--radius);
  padding: 7px 12px;
  background-color: var(--surface);
  color: var(--ink);
  font-size: 13px;
  font-weight: 600;
  line-height: 1.35;
  box-shadow: var(--shadow-xs);
  transition: border-color 140ms ease;
}
.batch-picker select:hover {
  border-color: var(--brand-border);
}
.batch-card {
  padding: 14px 18px;
}
.batch-title-row {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 14px;
}
.batch-heading {
  min-width: 0;
}
.batch-title-row h2 {
  margin: 0;
  color: var(--ink);
  font-size: 16px;
  font-weight: 700;
  letter-spacing: -0.015em;
}
.batch-description {
  margin: 3px 0 0;
  color: var(--muted);
  font-size: 12px;
  line-height: 1.5;
}
.batch-context-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 10px 16px;
  margin-top: 12px;
  padding-top: 10px;
  border-top: 1px solid var(--line);
}
.meta-inline {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px 16px;
  font-size: 12px;
}
.meta-inline > span {
  display: inline-flex;
  align-items: baseline;
  gap: 5px;
  color: var(--subtle);
}
.meta-inline em {
  font-style: normal;
  font-weight: 500;
}
.meta-inline strong {
  color: var(--ink);
  font-weight: 650;
}
.meta-inline strong.mono {
  font-family: var(--font-mono);
  font-size: 12px;
}
.meta-included {
  padding-left: 12px;
  border-left: 1px solid var(--line);
  color: var(--muted) !important;
}
.quick-alerts {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px;
}
.quick-chip {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  border: 1px solid;
  border-radius: 999px;
  padding: 2px 9px;
  font-size: 11.5px;
  font-weight: 600;
  line-height: 1.45;
  transition:
    filter 140ms ease,
    transform 120ms ease;
}
button.quick-chip:hover {
  filter: brightness(0.96);
  transform: translateY(-0.5px);
}
.chip-pending {
  border-color: var(--tone-pending-border);
  background: var(--tone-pending-bg);
  color: var(--tone-pending-fg);
}
.chip-unsupported {
  border-color: var(--tone-unsupported-border);
  background: var(--tone-unsupported-bg);
  color: var(--tone-unsupported-fg);
}
.chip-warning {
  border-color: var(--tone-failed-border);
  background: var(--tone-failed-bg);
  color: var(--tone-failed-fg);
}
.section-kicker {
  color: var(--subtle);
  font-size: 11px;
  font-weight: 700;
  letter-spacing: 0.06em;
  text-transform: uppercase;
}
.scope-banner {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px 10px;
  padding: 6px 12px;
  border: 1px solid var(--line);
  border-radius: var(--radius-sm);
  background: var(--surface-soft);
  color: var(--muted);
  font-size: 12px;
}
.scope-tag {
  font-weight: 700;
  color: var(--ink-soft);
}
.scope-desc {
  color: var(--subtle);
  font-weight: 450;
}
.scope-banner.is-filtered {
  padding: 9px 14px;
  border-color: var(--tone-missing-border);
  border-left: 3px solid var(--tone-missing-dot);
  background: var(--tone-missing-bg);
  color: var(--tone-missing-fg);
}
.scope-banner.is-filtered .scope-tag {
  color: var(--tone-missing-fg);
}
.scope-banner.is-filtered .scope-desc {
  color: #7c2d12;
}
.scope-reset {
  margin-left: auto;
  border: 1px solid var(--tone-missing-border);
  border-radius: var(--radius-xs);
  padding: 3px 9px;
  background: #fff;
  color: var(--tone-missing-fg);
  font-size: 12px;
  font-weight: 600;
}
.scope-reset:hover {
  background: #ffedd5;
}
/* L1 asymmetric hierarchy: 2 primary retrieval hero cards + 2x2 diagnostic tiles */
.kpi-grid {
  display: grid;
  grid-template-columns: minmax(0, 1.32fr) minmax(0, 1.32fr) minmax(0, 1fr) minmax(0, 1fr);
  grid-template-rows: auto auto;
  grid-template-areas:
    'recall precision valid unscored'
    'recall precision actual expected';
  gap: 10px 12px;
}
.kpi-slot-recall {
  grid-area: recall;
}
.kpi-slot-precision {
  grid-area: precision;
}
.kpi-slot-valid {
  grid-area: valid;
}
.kpi-slot-unscored {
  grid-area: unscored;
}
.kpi-slot-actual {
  grid-area: actual;
}
.kpi-slot-expected {
  grid-area: expected;
}
.kpi-card {
  padding: 12px 15px;
  border: 1px solid var(--line);
  border-radius: var(--radius-lg);
  background: var(--surface);
  box-shadow: var(--shadow-xs);
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  transition:
    border-color 140ms ease,
    background 140ms ease;
}
.kpi-card.is-actionable {
  cursor: pointer;
}
.kpi-card.is-actionable:hover {
  border-color: var(--brand-border);
  background: var(--surface-soft);
}
.kpi-compact-head {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
}
.kpi-hero {
  flex-direction: column;
  align-items: stretch;
  justify-content: space-between;
  padding: 16px 18px;
}
.kpi-hero-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}
.kpi-scale-tag {
  padding: 1px 6px;
  border-radius: 5px;
  background: var(--surface-muted);
  color: var(--subtle);
  font-family: var(--font-mono);
  font-size: 11px;
  font-weight: 600;
}
.kpi-primary-recall {
  border-top: 3px solid var(--brand);
}
.kpi-primary-precision {
  border-top: 3px solid var(--accent-blue);
}
.kpi-label {
  color: var(--muted);
  font-size: 12px;
  font-weight: 600;
}
.kpi-hero .kpi-label {
  font-size: 13px;
  color: var(--ink-soft);
}
.kpi-value {
  color: var(--ink);
  font-family: var(--font-mono);
  font-size: 22px;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
  letter-spacing: -0.02em;
  line-height: 1.05;
  flex: 0 0 auto;
}
.kpi-hero .kpi-value {
  margin: 10px 0 6px;
  font-size: 34px;
  letter-spacing: -0.035em;
}
.kpi-value.is-no-data {
  color: var(--subtle);
  font-family: var(--font-sans);
  font-size: 22px;
  letter-spacing: -0.01em;
}
.kpi-value.is-zero {
  color: var(--tone-zero-fg);
}
.kpi-card small {
  color: var(--subtle);
  font-size: 11px;
  line-height: 1.35;
}
.overview-grid {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1.32fr);
  gap: 14px;
  align-items: stretch;
}
.chart-card,
.metrics-card,
.cases-card {
  padding: 18px 20px;
}
.chart-card {
  display: flex;
  flex-direction: column;
}
.chart-stage {
  flex: 1;
  display: flex;
  align-items: center;
}
.card-heading {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 16px;
  margin-bottom: 12px;
}
.card-heading h2 {
  margin: 3px 0 0;
  color: var(--ink);
  font-size: 16px;
  font-weight: 700;
  letter-spacing: -0.01em;
}
.axis-note,
.table-note,
.list-note {
  color: var(--subtle);
  font-size: 12px;
  white-space: nowrap;
}
.status-legend {
  display: flex;
  flex-wrap: wrap;
  gap: 8px 14px;
  margin-top: 12px;
  padding-top: 12px;
  border-top: 1px solid var(--line);
  color: var(--muted);
  font-size: 11.5px;
}
.status-legend span {
  display: inline-flex;
  align-items: center;
  gap: 5px;
}
.legend-dot {
  display: inline-block;
  width: 7px;
  height: 7px;
  border-radius: 50%;
}
.cases-card {
  scroll-margin-top: 80px;
  padding-bottom: 16px;
}
.cases-heading {
  margin-bottom: 12px;
}
.filter-bar {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-end;
  gap: 10px;
  padding: 12px 14px;
  border-radius: var(--radius);
  background: var(--surface-soft);
}
.filter-field {
  display: flex;
  flex-direction: column;
  gap: 5px;
  color: var(--muted);
  font-size: 11.5px;
  font-weight: 600;
}
.filter-field select,
.filter-field input {
  min-width: 126px;
  min-height: 36px;
  height: auto;
  border: 1px solid var(--line-strong);
  border-radius: var(--radius-sm);
  padding: 7px 10px;
  background-color: var(--surface);
  color: var(--ink);
  font-size: 12.5px;
  line-height: 1.35;
  transition: border-color 140ms ease;
}
.filter-field select:hover,
.filter-field input:hover {
  border-color: var(--brand-border);
}
.filter-search {
  flex: 1;
  max-width: 260px;
}
.filter-search input {
  width: 100%;
}
.filter-bar .btn {
  margin-left: auto;
  height: 36px;
  white-space: nowrap;
}
.loading-card {
  min-height: 200px;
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
  padding: 18px 20px;
  border-color: var(--tone-failed-border);
  background: var(--tone-failed-bg);
}
.error-card strong {
  color: var(--tone-failed-fg);
}
.error-card p {
  margin: 6px 0 0;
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
@media (max-width: 1180px) {
  .kpi-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
    grid-template-areas:
      'recall precision'
      'valid unscored'
      'actual expected';
  }
  .overview-grid {
    grid-template-columns: minmax(0,1fr);
  }
}
@media (max-width: 960px) {
  .page-head {
    align-items: flex-start;
    flex-direction: column;
    gap: 12px;
  }
  .head-actions,
  .batch-picker,
  .batch-picker select {
    width: 100%;
  }
  .batch-picker {
    flex-direction: column;
    align-items: flex-start;
    gap: 6px;
  }
  .batch-picker select {
    min-width: 0;
  }
  .meta-included {
    padding-left: 0;
    border-left: 0;
  }
  .filter-bar {
    flex-wrap: wrap;
  }
  .filter-field { flex: 1 1 150px; }
  .filter-field select,
  .filter-field input {
    min-width: 0;
    width: 100%;
  }
  .filter-search {
    max-width: none;
  }
  .filter-bar .btn {
    margin-left: 0;
  }
}
@media (max-width: 620px) {
  .kpi-grid {
    grid-template-columns: 1fr;
    grid-template-areas:
      'recall'
      'precision'
      'valid'
      'unscored'
      'actual'
      'expected';
  }
  .kpi-hero .kpi-value {
    font-size: 28px;
  }
  .batch-card,
  .chart-card,
  .metrics-card,
  .cases-card {
    padding: 14px 16px;
  }
}
</style>
