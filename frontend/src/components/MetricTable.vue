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
          <th scope="col">数据缺失</th>
          <th scope="col">评分失败</th>
          <th scope="col">未评分</th>
        </tr>
      </thead>
      <tbody>
        <template v-for="(group, index) in ['retrieval', 'generation']" :key="group">
          <tr class="metric-group-row">
            <th colspan="8" scope="colgroup">
              <span>{{ groupLabel(group as MetricSummary['group']) }}</span>
              <small>逐指标独立统计</small>
            </th>
          </tr>
          <tr v-for="metric in metrics.filter((item) => item.group === group)" :key="metric.key">
            <th scope="row" class="metric-name">{{ metric.label }}</th>
            <td>
              <span class="mean-value" :class="meanTone(metric)">{{ metric.valueLabel }}</span>
            </td>
            <td class="num">{{ metric.validCount }}</td>
            <td class="num" :class="{ 'is-zero': metric.zeroCount > 0 }">{{ metric.zeroCount }}</td>
            <td class="num">{{ metric.notApplicableCount }}</td>
            <td class="num">{{ metric.missingCount }}</td>
            <td class="num">{{ metric.scoringFailedCount }}</td>
            <td class="num">{{ metric.notRunCount }}</td>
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
  min-width: 610px;
  border-collapse: collapse;
  font-size: 12px;
}
.metric-table th,
.metric-table td {
  padding: 10px 8px;
  border-bottom: 1px solid var(--line);
  text-align: center;
  white-space: nowrap;
}
.metric-table thead th {
  color: var(--muted);
  font-size: 11px;
  font-weight: 650;
  background: #f7f9fb;
  border-bottom: 1px solid #e4e9f0;
}
.metric-table .metric-col {
  min-width: 130px;
  text-align: left;
  padding-left: 12px;
}
.metric-name {
  text-align: left;
  padding-left: 12px;
  color: var(--ink);
  font-weight: 650;
}
.metric-group-row th {
  text-align: left;
  background: #fbfcfd;
  color: var(--ink);
  font-size: 11px;
  letter-spacing: 0.02em;
}
.metric-group-row th span {
  font-weight: 750;
}
.metric-group-row th small {
  margin-left: 8px;
  color: #98a2b3;
  font-weight: 400;
}
.num {
  font-variant-numeric: tabular-nums;
  color: #475467;
}
.num.is-zero {
  color: #b54708;
  font-weight: 700;
}
.mean-value {
  display: inline-block;
  min-width: 54px;
  padding: 3px 8px;
  border-radius: 7px;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
}
</style>
