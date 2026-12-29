<script setup lang="ts">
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
          <th scope="col">题目</th>
          <th scope="col">场景</th>
          <th scope="col">检索指标</th>
          <th scope="col">生成指标</th>
          <th scope="col">状态</th>
          <th scope="col"><span class="sr-only">操作</span></th>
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
          <td>
            <span class="scenario">{{ scenarioLabel(item.scenario) }}</span>
          </td>
          <td>
            <div class="mini-metrics">
              <span :class="metricStatusClass(item.retrieval.recallAtK)">
                <b>R</b> {{ valueDisplay(item.retrieval.recallAtK) }}
              </span>
              <span :class="metricStatusClass(item.retrieval.precisionAtK)">
                <b>P</b> {{ valueDisplay(item.retrieval.precisionAtK) }}
              </span>
            </div>
          </td>
          <td>
            <div class="mini-metrics">
              <span :class="metricStatusClass(item.generation.faithfulness)">
                <b>F</b> {{ valueDisplay(item.generation.faithfulness) }}
              </span>
              <span :class="metricStatusClass(item.generation.relevancy)">
                <b>R</b> {{ valueDisplay(item.generation.relevancy) }}
              </span>
            </div>
          </td>
          <td>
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
                <span
                  v-if="
                    item.expectedRefusal !== null &&
                    item.expectedRefusal !== item.actualRefusal
                  "
                  class="refusal-tag mismatch"
                >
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
}
.case-table {
  width: 100%;
  min-width: 980px;
  border-collapse: collapse;
  font-size: 12px;
}
.case-table th {
  color: var(--muted);
  font-size: 11px;
  font-weight: 650;
  text-align: left;
  padding: 0 12px 11px;
  border-bottom: 1px solid #e4e9f0;
  background: #fbfcfd;
  white-space: nowrap;
}
.case-table td {
  padding: 14px 12px;
  border-bottom: 1px solid var(--line);
  vertical-align: top;
}
.case-table tbody tr {
  cursor: pointer;
  transition: background 140ms ease;
}
.case-table tbody tr:hover {
  background: #f8fbfc;
}
.case-table tbody tr:last-child td {
  border-bottom: 0;
}
.case-main {
  min-width: 245px;
  max-width: 390px;
}
.case-id-line {
  display: flex;
  align-items: center;
  gap: 7px;
}
.case-id {
  font-family: ui-monospace, SFMono-Regular, Consolas, monospace;
  font-size: 11px;
  font-weight: 700;
  color: var(--brand);
  letter-spacing: 0.02em;
}
.excluded-tag {
  border: 1px solid #d0d5dd;
  border-radius: 5px;
  padding: 1px 5px;
  color: #667085;
  font-size: 10px;
  background: #f9fafb;
}
.case-question {
  margin: 5px 0 0;
  color: var(--ink);
  font-size: 13px;
  font-weight: 600;
  line-height: 1.5;
  display: -webkit-box;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 2;
  overflow: hidden;
}
.scenario {
  color: #475467;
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
  border-radius: 6px;
  padding: 2px 6px;
  white-space: nowrap;
  font-size: 11px;
  font-variant-numeric: tabular-nums;
}
.mini-metrics b {
  color: #667085;
  font-size: 10px;
  font-weight: 700;
}
.state-cell {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 5px;
}
.refusal-tags {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
}
.refusal-tag {
  border: 1px solid #d5dce6;
  border-radius: 5px;
  padding: 1px 5px;
  background: #f8fafc;
  color: #667085;
  font-size: 9px;
  font-weight: 700;
  white-space: nowrap;
}
.refusal-tag.expected {
  border-color: #bdd6fa;
  background: #f0f7ff;
  color: #175cd3;
}
.refusal-tag.actual {
  border-color: #f1c8a6;
  background: #fff3e8;
  color: #9a4b00;
}
.refusal-tag.mismatch,
.refusal-tag.warning {
  border-color: #f1bdb7;
  background: #fff3f2;
  color: #b42318;
}
.open-cell {
  text-align: right;
  white-space: nowrap;
}
.open-button {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  border: 1px solid #d7e0e8;
  border-radius: 7px;
  padding: 5px 8px 5px 10px;
  color: var(--brand);
  background: #fff;
  font-size: 12px;
  font-weight: 650;
}
.open-button:hover {
  border-color: var(--brand);
  background: #f2fbfb;
}
.open-button svg {
  width: 14px;
  height: 14px;
}
</style>
