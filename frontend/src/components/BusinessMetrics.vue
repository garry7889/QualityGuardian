<script setup lang="ts">
import { computed } from 'vue'
import type { EvaluationCase } from '@/domain/types'

const props = defineProps<{ cases: EvaluationCase[] }>()
const percent = new Intl.NumberFormat('zh-CN', { style: 'percent', maximumFractionDigits: 2 })

function rate(correct: number, total: number, pending = 0) {
  return {
    label: pending ? '待核验' : total ? percent.format(correct / total) : '无数据',
    count: pending ? `已核 ${total - pending}/${total} · 待核 ${pending}` : `${correct}/${total}`,
  }
}

function time(values: (number | null)[]) {
  const sorted = values.filter((n): n is number => n != null).sort((a, b) => a - b)
  const n = sorted.length
  const quantile = (p: number) => n ? sorted[Math.ceil(n * p / 100) - 1] + ' ms' : '无数据'
  return { valid: n, missing: values.length - n, p50: quantile(50), p95: quantile(95) }
}

// Aggregate only the current filter. Never infer correctness from judge scores.
const stats = computed(() => {
  const done = props.cases.flatMap(c => c.business ? [{
    ...c.business, expected: c.expectedRefusal, refused: c.actualRefusal,
  }] : [])
  const answers = done.filter(r => !r.expected)
  const refusals = done.filter(r => r.expected)
  function accuracy(rows: typeof done) {
    return rate(rows.filter(r => r.correct).length, rows.length, rows.filter(r => r.correct == null).length)
  }
  const count = (key: 'supported' | 'pairs' | 'invalid') => done.reduce((n, row) => n + row[key], 0)
  const citation = (status: string) => done.filter(r => r.citation_status === status).length
  const exclusions = new Map<string, number>()
  for (const row of props.cases) {
    if (!row.business) {
      const reason = row.executionError ?? '未采集'
      exclusions.set(reason, (exclusions.get(reason) ?? 0) + 1)
    }
  }
  return {
    completed: done.length, mock: done.some(r => r.adapter === 'mock'),
    coverage: rate(done.length, props.cases.length).label, exclusions,
    first: time(done.map(r => r.first_ms)), total: time(done.map(r => r.latency_ms)),
    answer: accuracy(answers), refusal: accuracy(refusals),
    falseRefusal: rate(answers.filter(r => r.refused).length, answers.length),
    citation: rate(count('supported'), count('pairs')), invalid: count('invalid'),
    missing: done.filter(r => r.citation_status === 'empty' && !r.refused).length,
    empty: citation('empty'), unmapped: citation('unmapped'), lost: citation('missing_record'),
  }
})
</script>

<template>
  <section class="card business" aria-label="问答业务指标">
    <header>
      <h2>问答业务指标</h2>
      <span>{{ stats.mock ? '模拟回放 · ' : '' }}正常结束 {{ stats.completed }}/{{ cases.length }} 题 · 覆盖率 {{ stats.coverage }}</span>
    </header>
    <div class="figures">
      <div data-metric="first">
        首字响应 P95
        <strong>{{ stats.first.p95 }}</strong>
        <small>P50 {{ stats.first.p50 }} · 有效 {{ stats.first.valid }} · 未采集 {{ stats.first.missing }}</small>
      </div>
      <div data-metric="answer">
        答案正确率
        <strong>{{ stats.answer.label }}</strong>
        <small>可答题 {{ stats.answer.count }}</small>
      </div>
      <div data-metric="citation">
        引用准确率
        <strong>{{ stats.citation.label }}</strong>
        <small>支持 / 已核引用对 {{ stats.citation.count }} · 无效 {{ stats.invalid }} 对</small>
      </div>
      <div data-metric="refusal">
        拒答正确率
        <strong>{{ stats.refusal.label }}</strong>
        <small>应拒题 {{ stats.refusal.count }}</small>
      </div>
    </div>
    <footer>
      <span>总耗时 P50 {{ stats.total.p50 }}，P95 {{ stats.total.p95 }}（有效 {{ stats.total.valid }}，未采集 {{ stats.total.missing }}）。
        同步回执仅记录总耗时。</span>
      <span>可答题误拒率 {{ stats.falseRefusal.label }}（{{ stats.falseRefusal.count }}）</span>
      <span>空引用 {{ stats.empty }} 题，其中作答缺引 {{ stats.missing }} 题。缺记录 {{ stats.lost }} 题，主张未映射 {{ stats.unmapped }} 题。</span>
      <span v-for="[reason, count] in stats.exclusions" :key="reason">排除 {{ reason }} × {{ count }}</span>
    </footer>
  </section>
</template>

<style scoped>
.business { padding: 20px; color: var(--muted); font-size: 13px; font-variant-numeric: tabular-nums; }
header, footer { display: flex; flex-wrap: wrap; align-items: center; gap: 6px 18px; }
header { justify-content: space-between; }
h2 { margin: 0; font-size: 17px; color: var(--ink); }
.figures { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 18px; margin: 18px 0; }
.figures > div { display: grid; align-content: start; gap: 6px; }
strong { font-size: 23px; line-height: 1.3; color: var(--brand-dark); }
small, footer { font-size: 12px; line-height: 1.6; }
footer { border-top: 1px solid var(--line); padding-top: 12px; }
@media (max-width: 1000px) { .figures { grid-template-columns: 1fr 1fr; } }
@media (max-width: 490px) { .figures { grid-template-columns: 1fr; } }
</style>
