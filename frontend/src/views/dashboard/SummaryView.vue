<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import type { LocationQueryValue } from 'vue-router'
import { dataSourceLabel, qualityApi } from '@/api'
import { countUnscoredMetrics, filterCases, summarizeCases } from '@/domain/summarize'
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
const searchFilter = computed({
  get: () => filters.value.query,
  set: (value: string) => updateQuery({ q: value.trim() ? value : undefined }),
})

const filteredCases = computed(() => filterCases(batch.value?.cases ?? [], filters.value))
const summary = computed(() => summarizeCases(filteredCases.value, batch.value?.k ?? 3))
const scenarios = computed(() => [...new Set((batch.value?.cases ?? []).map((item) => item.scenario))])
const hasActiveFilters = computed(
  () =>
    filters.value.scenario !== 'all' ||
    filters.value.status !== 'all' ||
    filters.value.refusal !== 'all' ||
    filters.value.context !== 'all' ||
    Boolean(filters.value.query),
)
const chartPoints = computed(() => {
  const points: Array<{ key: string; label: string; value: number; color: string }> = []
  if (summary.value.retrieval.recallAtK.average !== null) {
    points.push({
      key: 'recall',
      label: summary.value.retrieval.recallAtK.label,
      value: summary.value.retrieval.recallAtK.average,
      color: '#0e7490',
    })
  }
  if (summary.value.retrieval.precisionAtK.average !== null) {
    points.push({
      key: 'precision',
      label: summary.value.retrieval.precisionAtK.label,
      value: summary.value.retrieval.precisionAtK.average,
      color: '#2457d6',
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

async function loadBatch(batchId: string): Promise<void> {
  if (!batchId) {
    batch.value = null
    loading.value = false
    return
  }
  loading.value = true
  error.value = ''
  try {
    batch.value = await qualityApi.getBatch(batchId)
  } catch (caught) {
    error.value = caught instanceof Error ? caught.message : '读取批次失败'
    batch.value = null
  } finally {
    loading.value = false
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

onMounted(async () => {
  try {
    batches.value = await qualityApi.listBatches()
    if (!batches.value.length) {
      error.value = '没有可用批次'
      return
    }
    if (!selectedBatchId.value) {
      await router.replace({ path: '/', query: { ...route.query, batch: batches.value[0].batchId } })
    }
  } catch (caught) {
    error.value = caught instanceof Error ? caught.message : '读取批次列表失败'
  }
})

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
      <div>
        <p class="eyebrow">R1 · 离线最小闭环</p>
        <h1>单轮汇总</h1>
        <p class="lede">
          核对检索与生成状态，点击题目查看单题证据。当前数据源：
          <strong>{{ dataSourceLabel }}</strong>。
        </p>
      </div>
      <div class="head-actions">
        <label class="batch-picker" for="batch-select">
          <span>批次</span>
          <select id="batch-select" :value="selectedBatchId" @change="onBatchChange">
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
    </div>

    <template v-else-if="batch && !loading">
      <section class="card batch-card">
        <div class="batch-title-row">
          <div>
            <span class="section-kicker">当前批次</span>
            <h2>{{ batch.title }}</h2>
          </div>
          <StatusBadge :label="dataSourceLabel" tone="status-not-applicable" />
        </div>
        <div class="meta-strip" aria-label="批次元数据">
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
            <strong>{{ batch.indexVersion }}</strong>
          </div>
          <div>
            <span>k 值</span>
            <strong>{{ batch.k }}</strong>
          </div>
          <div>
            <span>当前筛选 / 总题</span>
            <strong>{{ filteredCases.length }} / {{ batch.cases.length }}</strong>
          </div>
        </div>
        <p v-if="batch.description" class="batch-description">{{ batch.description }}</p>
        <div class="batch-footnote">
          <span>当前筛选共 {{ filteredCases.length }} 题</span>
          <span>单轮汇总纳入 {{ includedCaseCount }} 题</span>
          <span v-if="excludedCaseCount > 0">多轮暂不支持，单列 {{ excludedCaseCount }} 题</span>
          <span>预期拒答 {{ summary.expectedRefusalCases }} / 实际拒答 {{ summary.actualRefusalCases }}</span>
          <span v-if="summary.pendingContextCases > 0">上下文待补充 {{ summary.pendingContextCases }} 题</span>
          <span v-if="summary.dataAnomalyCases > 0">标注异常 {{ summary.dataAnomalyCases }} 题</span>
        </div>
      </section>

      <div
        class="scope-banner"
        :class="{ 'is-filtered': hasActiveFilters }"
        role="status"
      >
        <strong>{{ hasActiveFilters ? '当前筛选子集' : '整批汇总' }}</strong>
        <span v-if="hasActiveFilters">
          以下 KPI 只统计当前筛选出的题目，不代表整批总分。
        </span>
        <span v-else>未筛选，KPI 与后端批次 metrics 口径对齐。</span>
      </div>

      <section class="kpi-grid" aria-label="当前筛选的指标概览">
        <article class="kpi-card">
          <span class="kpi-label">单轮有效题</span>
          <strong class="kpi-value">{{ summary.retrieval.validCaseCount }}</strong>
          <small>检索指标同时有效的题数</small>
        </article>
        <article class="kpi-card">
          <span class="kpi-label">{{ summary.retrieval.recallAtK.label }} 均值</span>
          <strong class="kpi-value" :class="kpiClass(summary.retrieval.recallAtK)">
            {{ summary.retrieval.recallAtK.valueLabel }}
          </strong>
          <small>有效题均值 · 0–1</small>
        </article>
        <article class="kpi-card">
          <span class="kpi-label">{{ summary.retrieval.precisionAtK.label }} 均值</span>
          <strong class="kpi-value" :class="kpiClass(summary.retrieval.precisionAtK)">
            {{ summary.retrieval.precisionAtK.valueLabel }}
          </strong>
          <small>有效题均值 · 0–1</small>
        </article>
        <article class="kpi-card">
          <span class="kpi-label">未评分指标</span>
          <strong class="kpi-value">{{ unscoredCount }}</strong>
          <small>Faithfulness / Relevancy</small>
        </article>
        <article class="kpi-card">
          <span class="kpi-label">实际拒答</span>
          <strong class="kpi-value">{{ summary.actualRefusalCases }}</strong>
          <small>response.status = refused</small>
        </article>
        <article class="kpi-card">
          <span class="kpi-label">预期拒答</span>
          <strong class="kpi-value">{{ summary.expectedRefusalCases }}</strong>
          <small>scenario = refusal</small>
        </article>
      </section>

      <div class="overview-grid">
        <section class="card chart-card">
          <div class="card-heading">
            <div>
              <span class="section-kicker">检索表现</span>
              <h2>有效指标均值</h2>
            </div>
            <span class="axis-note">0–1 刻度</span>
          </div>
          <RetrievalBarChart :points="chartPoints" />
        </section>

        <section class="card metrics-card">
          <div class="card-heading">
            <div>
              <span class="section-kicker">五态与过渡态</span>
              <h2>指标状态计数</h2>
            </div>
            <span class="table-note">有效包含零分</span>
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

      <section class="card cases-card">
        <div class="card-heading cases-heading">
          <div>
            <span class="section-kicker">单题下钻</span>
            <h2>逐题列表</h2>
          </div>
          <span class="list-note">
            {{ filteredCases.length }} / {{ batch.cases.length }} 题
            <template v-if="hasActiveFilters"> · 已应用筛选</template>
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
  gap: 20px;
}
.page-head {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 24px;
  padding: 8px 2px 2px;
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
  font-size: clamp(28px, 3vw, 40px);
  letter-spacing: -0.04em;
  line-height: 1.1;
}
.lede {
  margin: 10px 0 0;
  max-width: 760px;
  color: var(--muted);
  font-size: 13px;
}
.lede strong {
  color: var(--ink);
  font-weight: 650;
}
.head-actions {
  flex: 0 0 auto;
}
.batch-picker {
  display: flex;
  flex-direction: column;
  gap: 6px;
  color: var(--muted);
  font-size: 11px;
  font-weight: 650;
}
.batch-picker select {
  min-width: 290px;
  border: 1px solid #cfd8e3;
  border-radius: 10px;
  padding: 9px 34px 9px 12px;
  background: #fff;
  color: var(--ink);
  font-weight: 600;
  box-shadow: 0 1px 2px rgba(16, 24, 40, 0.04);
}
.batch-card {
  padding: 22px 24px;
}
.batch-title-row {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 18px;
}
.batch-title-row h2 {
  margin: 4px 0 0;
  color: var(--ink);
  font-size: 20px;
  letter-spacing: -0.02em;
}
.section-kicker {
  color: #7c8999;
  font-size: 10px;
  font-weight: 800;
  letter-spacing: 0.11em;
  text-transform: uppercase;
}
.meta-strip {
  display: grid;
  grid-template-columns: repeat(5, minmax(0, 1fr));
  gap: 12px;
  margin-top: 20px;
  padding-top: 16px;
  border-top: 1px solid var(--line);
}
.meta-strip > div {
  display: flex;
  flex-direction: column;
  gap: 4px;
  min-width: 0;
}
.meta-strip span {
  color: #8b97a8;
  font-size: 10px;
  font-weight: 650;
  letter-spacing: 0.03em;
}
.meta-strip strong {
  overflow: hidden;
  color: #344054;
  font-size: 13px;
  font-weight: 650;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.batch-description {
  margin: 16px 0 0;
  color: var(--muted);
  font-size: 12px;
  line-height: 1.7;
}
.batch-footnote {
  display: flex;
  flex-wrap: wrap;
  gap: 8px 18px;
  margin-top: 14px;
  color: #667085;
  font-size: 11px;
}
.batch-footnote span::before {
  content: '·';
  margin-right: 7px;
  color: #b2bdca;
}
.batch-footnote span:first-child::before {
  content: '';
  margin: 0;
}
.scope-banner {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px 12px;
  margin: 0 0 12px;
  padding: 9px 14px;
  border: 1px solid #bfd4ee;
  border-left: 4px solid #2457d6;
  border-radius: 10px;
  background: #f4f8ff;
  color: #175cd3;
  font-size: 12px;
}
.scope-banner strong {
  font-size: 12px;
  font-weight: 800;
  letter-spacing: 0.02em;
}
.scope-banner span {
  color: #53657d;
  font-weight: 500;
}
.scope-banner.is-filtered {
  border-color: #f0c9a8;
  border-left-color: #c2410c;
  background: #fff7ed;
  color: #9a3412;
}
.scope-banner.is-filtered span {
  color: #8a5a3b;
}
.kpi-grid {
  display: grid;
  grid-template-columns: repeat(6, minmax(0, 1fr));
  gap: 14px;
}
.kpi-card {
  min-height: 132px;
  padding: 18px 18px 16px;
  border: 1px solid var(--line);
  border-radius: var(--radius-lg);
  background: var(--surface);
  box-shadow: var(--shadow-xs);
  display: flex;
  flex-direction: column;
  justify-content: space-between;
}
.kpi-label {
  color: #667085;
  font-size: 11px;
  font-weight: 650;
}
.kpi-value {
  margin: 12px 0 8px;
  color: var(--ink);
  font-size: 31px;
  font-variant-numeric: tabular-nums;
  letter-spacing: -0.04em;
  line-height: 1;
}
.kpi-value.is-no-data {
  color: #98a2b3;
  font-size: 22px;
  letter-spacing: -0.02em;
}
.kpi-value.is-zero {
  color: #b54708;
}
.kpi-card small {
  color: #98a2b3;
  font-size: 10px;
}
.overview-grid {
  display: grid;
  grid-template-columns: minmax(0, 1.02fr) minmax(0, 1.25fr);
  gap: 16px;
}
.chart-card,
.metrics-card,
.cases-card {
  padding: 20px 22px;
}
.card-heading {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 16px;
  margin-bottom: 14px;
}
.card-heading h2 {
  margin: 4px 0 0;
  color: var(--ink);
  font-size: 16px;
  letter-spacing: -0.01em;
}
.axis-note,
.table-note,
.list-note {
  color: #98a2b3;
  font-size: 11px;
  white-space: nowrap;
}
.status-legend {
  display: flex;
  flex-wrap: wrap;
  gap: 7px 14px;
  margin-top: 15px;
  padding-top: 13px;
  border-top: 1px solid var(--line);
  color: #667085;
  font-size: 10px;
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
  padding-bottom: 18px;
}
.cases-heading {
  margin-bottom: 16px;
}
.filter-bar {
  display: flex;
  align-items: flex-end;
  gap: 12px;
  padding: 14px;
  border: 1px solid #e6ecf2;
  border-radius: 12px;
  background: #fafcfd;
}
.filter-field {
  display: flex;
  flex-direction: column;
  gap: 5px;
  color: #7d8999;
  font-size: 10px;
  font-weight: 700;
}
.filter-field select,
.filter-field input {
  min-width: 132px;
  height: 35px;
  border: 1px solid #d3dce6;
  border-radius: 8px;
  padding: 0 9px;
  background: #fff;
  color: #344054;
  font-size: 12px;
}
.filter-search {
  flex: 1;
  max-width: 250px;
}
.filter-search input {
  width: 100%;
}
.filter-bar .btn {
  margin-left: auto;
  height: 35px;
}
.loading-card {
  min-height: 220px;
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
}
.error-card strong {
  color: #b42318;
}
.error-card p {
  margin: 6px 0 0;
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
@media (max-width: 1120px) {
  .kpi-grid {
    grid-template-columns: repeat(3, minmax(0, 1fr));
  }
  .overview-grid {
    grid-template-columns: 1fr;
  }
}
@media (max-width: 900px) {
  .page-head {
    align-items: flex-start;
    flex-direction: column;
  }
  .head-actions,
  .batch-picker,
  .batch-picker select {
    width: 100%;
  }
  .meta-strip {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
  .filter-bar {
    flex-wrap: wrap;
  }
  .filter-field,
  .filter-field select,
  .filter-field input {
    flex: 1 1 160px;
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
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
  .kpi-card {
    min-height: 118px;
  }
  .kpi-value {
    font-size: 26px;
  }
  .batch-card,
  .chart-card,
  .metrics-card,
  .cases-card {
    padding: 16px;
  }
}
</style>
