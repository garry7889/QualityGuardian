<script setup lang="ts">
import type { MetricSummary } from '@/domain/types'

defineProps<{
  metrics: MetricSummary[]
}>()

function groupLabel(group: MetricSummary['group']): string {
  return group === 'retrieval' ? '检索指标' : '生成指标'
}

function meanTone(metric: MetricSummary): string {
  if (metric.meanKind === 'value') {
    return metric.average === 0 ? 'status-zero' : 'status-valid'
  }
  if (metric.meanKind === 'not_run') return 'status-not-run'
  if (metric.meanKind === 'pending_context') return 'status-pending'
  if (metric.meanKind === 'not_applicable') return 'status-not-applicable'
  if (metric.meanKind === 'missing') return 'status-missing'
  if (metric.meanKind === 'scoring_failed') return 'status-scoring-failed'
  return 'status-not-applicable'
}
</script>

<template>
  <div class="table-wrap">
    <table class="metric-table">
      <caption class="sr-only">按指标统计有效题、零分、不适用、数据缺失、评分失败和未评分数量</caption>
      <thead>
        <tr>
          <th scope="col" class="metric-col">指标</th>
          <th scope="col">均值</th>
          <th scope="col">有效</th>
          <th scope="col">零分</th>
          <th scope="col">不适用</th>
          <th scope="col">缺失</th>
          <th scope="col">失败</th>
          <th scope="col">未评分</th>
        </tr>
      </thead>
      <tbody>
        <template v-for="group in ['retrieval', 'generation']" :key="group">
          <tr class="metric-group-row">
            <th colspan="8" scope="colgroup">
              <span>{{ groupLabel(group as MetricSummary['group']) }}</span>
              <small>逐指标独立分母</small>
            </th>
          </tr>
          <tr
            v-for="metric in metrics.filter((item) => item.group === group)"
            :key="metric.key"
            class="metric-data-row"
          >
            <th scope="row" class="metric-name">{{ metric.label }}</th>
            <td>
              <span class="mean-value" :class="meanTone(metric)">{{ metric.valueLabel }}</span>
            </td>
            <td class="num" :class="{ 'is-positive': metric.validCount > 0 }">
              {{ metric.validCount }}
            </td>
            <td class="num" :class="{ 'is-zero': metric.zeroCount > 0 }">{{ metric.zeroCount }}</td>
            <td class="num" :class="{ 'is-dim': metric.notApplicableCount === 0 }">
              {{ metric.notApplicableCount }}
            </td>
            <td class="num" :class="{ 'is-missing': metric.missingCount > 0, 'is-dim': metric.missingCount === 0 }">
              {{ metric.missingCount }}
            </td>
            <td class="num" :class="{ 'is-failed': metric.scoringFailedCount > 0, 'is-dim': metric.scoringFailedCount === 0 }">
              {{ metric.scoringFailedCount }}
            </td>
            <td class="num" :class="{ 'is-dim': metric.notRunCount === 0 }">
              {{ metric.notRunCount }}
            </td>
          </tr>
        </template>
      </tbody>
    </table>
  </div>
</template>

<style scoped>
.table-wrap {
  overflow-x: auto;
}
.metric-table {
  width: 100%;
  min-width: 500px;
  border-collapse: collapse;
  font-size: 12px;
}
.metric-table th,
.metric-table td {
  padding: 9px 7px;
  border-bottom: 1px solid var(--line);
  text-align: center;
  white-space: nowrap;
}
.metric-table thead th {
  color: var(--muted);
  font-size: 12px;
  font-weight: 600;
  background: var(--surface-soft);
  border-bottom: 1px solid var(--line-strong);
}
.metric-table .metric-col {
  min-width: 118px;
  text-align: left;
  padding-left: 10px;
}
.metric-name {
  text-align: left;
  padding-left: 10px;
  color: var(--ink);
  font-size: 13px;
  font-weight: 600;
}
.metric-group-row th {
  text-align: left;
  padding: 7px 10px;
  background: var(--surface-soft);
  color: var(--ink-soft);
  font-size: 11px;
  letter-spacing: 0.02em;
}
.metric-group-row th span {
  font-weight: 700;
}
.metric-group-row th small {
  margin-left: 8px;
  color: var(--subtle);
  font-weight: 400;
}
.metric-data-row {
  transition: background 120ms ease;
}
.metric-data-row:hover {
  background: var(--surface-soft);
}
.metric-table tbody tr:last-child th,
.metric-table tbody tr:last-child td {
  border-bottom: 0;
}
.num {
  font-family: var(--font-mono);
  font-variant-numeric: tabular-nums;
  color: var(--ink-soft);
  font-weight: 500;
}
.num.is-dim {
  color: #94a3b8;
  font-weight: 400;
}
.num.is-positive {
  color: var(--ink);
  font-weight: 700;
}
.num.is-zero {
  color: var(--tone-zero-fg);
  font-weight: 700;
}
.num.is-missing {
  color: var(--tone-missing-fg);
  font-weight: 700;
}
.num.is-failed {
  color: var(--tone-failed-fg);
  font-weight: 700;
}
.mean-value {
  display: inline-block;
  min-width: 60px;
  padding: 3px 8px;
  border: 1px solid transparent;
  border-radius: var(--radius-xs);
  font-size: 12px;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
}
</style>
