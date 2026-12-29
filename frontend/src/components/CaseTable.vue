<script setup lang="ts">
import { isRefusalMismatch } from '@/domain/summarize'
import type { EvaluationCase } from '@/domain/types'
import {
  CASE_STATE_LABELS,
  caseStateTone,
  dataWarningLabel,
  metricStatusClass,
  scenarioLabel,
  valueDisplay,
} from '@/domain/metrics'
import StatusBadge from './StatusBadge.vue'

defineProps<{
  cases: EvaluationCase[]
  k: number
}>()

const emit = defineEmits<{
  open: [caseId: string]
}>()
</script>

<template>
  <div class="case-table-wrap">
    <table class="case-table">
      <caption class="sr-only">当前筛选下的评估题列表</caption>
      <thead>
        <tr>
          <th scope="col" class="col-case">题目</th>
          <th scope="col" class="col-scenario">场景</th>
          <th scope="col" class="col-retrieval">检索指标</th>
          <th scope="col" class="col-generation">生成指标</th>
          <th scope="col" class="col-status">状态</th>
          <th scope="col" class="col-action"><span class="sr-only">操作</span></th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="item in cases" :key="item.caseId" @click="emit('open', item.caseId)">
          <td class="case-main">
            <div class="case-id-line">
              <span class="case-id">{{ item.caseId }}</span>
              <span v-if="!item.includeInSingleTurnSummary" class="excluded-tag">多轮单列</span>
            </div>
            <p class="case-question" :title="item.question">{{ item.question }}</p>
          </td>
          <td class="col-scenario">
            <span class="scenario">{{ scenarioLabel(item.scenario) }}</span>
          </td>
          <td class="col-retrieval">
            <div class="mini-metrics">
              <span
                :class="metricStatusClass(item.retrieval.recallAtK)"
                :title="`Recall@${k}: ${valueDisplay(item.retrieval.recallAtK)}`"
              >
                <b>R</b>
                <span class="metric-text">{{ valueDisplay(item.retrieval.recallAtK) }}</span>
              </span>
              <span
                :class="metricStatusClass(item.retrieval.precisionAtK)"
                :title="`Precision@${k}: ${valueDisplay(item.retrieval.precisionAtK)}`"
              >
                <b>P</b>
                <span class="metric-text">{{ valueDisplay(item.retrieval.precisionAtK) }}</span>
              </span>
            </div>
          </td>
          <td class="col-generation">
            <div class="mini-metrics">
              <span
                :class="metricStatusClass(item.generation.faithfulness)"
                :title="`Faithfulness: ${valueDisplay(item.generation.faithfulness)}`"
              >
                <b>F</b>
                <span class="metric-text">{{ valueDisplay(item.generation.faithfulness) }}</span>
              </span>
              <span
                :class="metricStatusClass(item.generation.relevancy)"
                :title="`Relevancy: ${valueDisplay(item.generation.relevancy)}`"
              >
                <b>R</b>
                <span class="metric-text">{{ valueDisplay(item.generation.relevancy) }}</span>
              </span>
            </div>
          </td>
          <td class="col-status">
            <div class="state-cell">
              <StatusBadge
                :label="CASE_STATE_LABELS[item.state]"
                :tone="caseStateTone(item.state)"
                dot
              />
              <div
                v-if="
                  item.expectedRefusal !== null ||
                  item.actualRefusal ||
                  item.dataWarning !== null
                "
                class="refusal-tags"
              >
                <span v-if="item.expectedRefusal === true" class="refusal-tag expected">
                  预期拒答
                </span>
                <span v-if="item.expectedRefusal === null" class="refusal-tag warning">
                  意图未知
                </span>
                <span v-if="item.actualRefusal" class="refusal-tag actual">实际拒答</span>
                <span v-if="isRefusalMismatch(item)" class="refusal-tag mismatch">
                  预期≠实际
                </span>
                <span
                  v-if="item.dataWarning"
                  class="refusal-tag warning"
                  :title="dataWarningLabel(item.dataWarning)"
                >
                  标注异常
                </span>
              </div>
            </div>
          </td>
          <td class="open-cell">
            <button
              type="button"
              class="open-button"
              :aria-label="`查看 ${item.caseId} 逐题明细`"
              @click.stop="emit('open', item.caseId)"
            >
              明细
              <svg viewBox="0 0 16 16" aria-hidden="true">
                <path
                  d="m6 3.5 4.5 4.5L6 12.5"
                  fill="none"
                  stroke="currentColor"
                  stroke-linecap="round"
                  stroke-linejoin="round"
                  stroke-width="1.6"
                />
              </svg>
            </button>
          </td>
        </tr>
      </tbody>
    </table>
  </div>
</template>

<style scoped>
.case-table-wrap {
  overflow-x: auto;
  margin-top: 12px;
}
.case-table {
  width: 100%;
  min-width: 780px;
  border-collapse: collapse;
  font-size: 13px;
}
.case-table th {
  color: var(--muted);
  font-size: 12px;
  font-weight: 600;
  text-align: left;
  padding: 9px 10px;
  border-bottom: 1px solid var(--line-strong);
  background: var(--surface-soft);
  white-space: nowrap;
}
.case-table td {
  padding: 12px 10px;
  border-bottom: 1px solid var(--line);
  vertical-align: middle;
}
.case-table tbody tr {
  cursor: pointer;
  transition: background 140ms ease;
}
.case-table tbody tr:hover {
  background: var(--surface-soft);
}
.case-table tbody tr:last-child td {
  border-bottom: 0;
}
.case-main {
  min-width: 196px;
  width: 34%;
}
.col-scenario {
  width: 86px;
}
.col-retrieval {
  width: 162px;
}
.col-generation {
  width: 130px;
}
.col-status {
  width: 174px;
}
.col-action,
.open-cell {
  width: 74px;
}
.case-id-line {
  display: flex;
  align-items: center;
  gap: 6px;
}
.case-id {
  font-family: var(--font-mono);
  font-size: 12px;
  font-weight: 700;
  color: var(--brand-dark);
  letter-spacing: 0.01em;
}
.excluded-tag {
  border: 1px solid var(--line-strong);
  border-radius: 5px;
  padding: 1px 6px;
  color: var(--muted);
  font-size: 11px;
  font-weight: 500;
  background: var(--surface-soft);
}
.case-question {
  margin: 4px 0 0;
  color: var(--ink);
  font-size: 13px;
  font-weight: 550;
  line-height: 1.48;
  display: -webkit-box;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 2;
  overflow: hidden;
}
.scenario {
  display: inline-block;
  color: var(--ink-soft);
  font-size: 12px;
  white-space: nowrap;
}
.mini-metrics {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 5px;
}
.mini-metrics > span {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  max-width: 156px;
  border: 1px solid transparent;
  border-radius: var(--radius-xs);
  padding: 2px 7px;
  white-space: nowrap;
  font-size: 11px;
  font-weight: 600;
  font-variant-numeric: tabular-nums;
}
/* L2 list color de-noising: keep normal/unscored baseline quiet so anomalies stand out immediately */
.mini-metrics > span.status-valid {
  border-color: var(--line);
  background: var(--surface-soft);
  color: var(--ink);
}
.mini-metrics > span.status-valid b {
  color: var(--tone-valid-fg);
}
.mini-metrics > span.status-not-run,
.mini-metrics > span.status-not-applicable {
  border-color: transparent;
  background: var(--surface-soft);
  color: var(--subtle);
  font-weight: 500;
}
.mini-metrics > span.status-not-run b,
.mini-metrics > span.status-not-applicable b {
  color: #94a3b8;
}
.mini-metrics b {
  color: var(--muted);
  font-family: var(--font-mono);
  font-size: 11px;
  font-weight: 700;
  flex: 0 0 auto;
}
.metric-text {
  overflow: hidden;
  text-overflow: ellipsis;
}
.state-cell {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 5px;
}
.state-cell :deep(.status-badge.status-valid) {
  border-color: var(--line);
  background: var(--surface);
  color: var(--ink-soft);
}
.state-cell :deep(.status-badge.status-valid .status-dot) {
  background: var(--tone-valid-dot);
}
.state-cell :deep(.status-badge.status-not-applicable) {
  border-color: var(--line);
  background: var(--surface-soft);
  color: var(--muted);
}
.refusal-tags {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
}
.refusal-tag {
  border: 1px solid var(--line-strong);
  border-radius: 5px;
  padding: 1px 6px;
  background: var(--surface-soft);
  color: var(--muted);
  font-size: 11px;
  font-weight: 600;
  line-height: 1.35;
  white-space: nowrap;
}
.refusal-tag.expected {
  border-color: var(--tone-not-run-border);
  background: var(--tone-not-run-bg);
  color: var(--tone-not-run-fg);
}
.refusal-tag.actual {
  border-color: var(--tone-missing-border);
  background: var(--tone-missing-bg);
  color: var(--tone-missing-fg);
}
.refusal-tag.mismatch,
.refusal-tag.warning {
  border-color: var(--tone-failed-border);
  background: var(--tone-failed-bg);
  color: var(--tone-failed-fg);
}
.open-cell {
  text-align: right;
  white-space: nowrap;
}
.open-button {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  border: 1px solid var(--line-strong);
  border-radius: 7px;
  padding: 5px 8px 5px 10px;
  color: var(--brand-dark);
  background: var(--surface);
  font-size: 12px;
  font-weight: 600;
  transition:
    border-color 140ms ease,
    background 140ms ease,
    color 140ms ease;
}
.open-button:hover {
  border-color: var(--brand);
  background: var(--brand-soft);
}
.open-button svg {
  width: 14px;
  height: 14px;
  transition: transform 140ms ease;
}
.case-table tbody tr:hover .open-button svg {
  transform: translateX(2px);
}
</style>
