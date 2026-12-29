<script lang="ts">
// Keep linked results during SPA navigation, without persisting records to browser storage.
const sessionRetests = ref<Record<string, Retest[]>>({})
</script>
<script setup lang="ts">
import { computed, ref, shallowRef, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { dataSourceMode, qualityApi } from '@/api'
import { loadRounds, retest, type Retest } from '@/api/experiments'
import { loadSnapshot, loadTrends } from '@/api/snapshot'
import type { Change, Comparison, TrendPoint } from '@/domain/experiments'
import type { BatchMeta, EvaluationBatch } from '@/domain/types'
import { compare, metrics, representative, settingsLine, signed, trendPoint } from '@/domain/experiments'
import { scenarioLabel } from '@/domain/metrics'
import { formatChartScore as fmt } from '@/charts/chartTheme'
import TrendChart from '@/charts/TrendChart.vue'
import CauseBadge from '@/components/CauseBadge.vue'

const route = useRoute()
const router = useRouter()
const report = computed(() => route.name === 'report')
const sample = dataSourceMode === 'sample'
const rounds = shallowRef<BatchMeta[]>([])
const points = shallowRef<TrendPoint[]>([])
const offline = shallowRef<EvaluationBatch[]>([])
const unavailable = ref<string[]>([])
const loading = ref(true)
const error = ref('')
const notice = ref('')
const loadingExport = ref(false)
const scenarios = ['all','single_hop','multi_hop','refusal','coreference']
const scenario = computed(() => scenarios.find(s => s === route.query.scenario) ?? 'all')
const scene = computed(() => scenario.value === 'all' ? '全部场景' : scenarioLabel(scenario.value))
const selected = computed(() => rounds.value.find(b => b.batchId === route.query.experiment) ?? rounds.value.at(-1))
const baseline = computed(() => rounds.value.find(b => b.batchId === route.query.base && b !== selected.value)
  ?? rounds.value.filter(b => b !== selected.value).at(-1))

const active = computed(() => {
  const index = rounds.value.findIndex(b => b.batchId === route.query.focus)
  return index < 0 ? rounds.value.indexOf(selected.value!) : index
})
const focus = computed(() => rounds.value[active.value])
const snapshot = shallowRef<Comparison | null>(null)
const comparing = ref(false)
const comparisonError = ref('')
const analysis = computed<Comparison | null>(() => {
  if (!baseline.value || !selected.value) return null
  if (!sample) return snapshot.value
  return compare(offline.value[rounds.value.indexOf(baseline.value)], offline.value[rounds.value.indexOf(selected.value)], scenario.value)
})
const filter = computed<import('@/domain/types').MetricKey | 'all'>(() => metrics.find(m => m.key === route.query.metric)?.key ?? 'all')
const drops = computed(() => analysis.value?.drops.filter(c => filter.value === 'all' || c.key === filter.value) ?? [])
const key = computed(() => JSON.stringify([snapshot.value?.snapshotId, baseline.value?.batchId, selected.value?.batchId, scenario.value, filter.value]))
const results = sessionRetests
const busy = ref(false)
const pairQuery = computed(() => ({
  base: baseline.value?.batchId, experiment: selected.value?.batchId,
  scenario: scenario.value, metric: filter.value, snapshot: snapshot.value?.snapshotId,
}))
const summaryLink = (batch: BatchMeta) => ({ path: '/', query: {
  batch: batch.batchId, scenario: scenario.value === 'all' ? undefined : scenario.value,
} })
function roundLabel(b: BatchMeta) {
  return sample ? b.batchId + '　' + b.title
    : new Date(b.createdAt).toLocaleString('zh-CN', {hour12:false}) + '　' + b.batchId.slice(0, 8)
}
function caseLink(batch: BatchMeta, change: Change) {
  const side = batch.batchId === baseline.value?.batchId ? 'baseline' : 'experiment'
  const id = sample ? change.id : change.attempts?.[side] || 'unresolved'
  return { name: 'case-detail', params: { batchId: batch.batchId, caseId: id },
    query: { ...pairQuery.value, from: String(route.name) } }
}
function set(name: string, value: string) {
  const query: import('vue-router').LocationQueryRaw = { ...route.query, ...pairQuery.value, [name]: value }
  if (['base','experiment','scenario'].includes(name)) delete query.snapshot
  if (name === 'experiment') query.focus = value
  router.replace({ query })
}
function choose(name: string, event: Event) {
  set(name, (event.target as HTMLSelectElement).value)
}
let request = 0
async function load() {
  const ticket = ++request
  loading.value = true
  error.value = ''
  try {
    if (sample) {
      const data = await loadRounds(qualityApi, true)
      if (ticket !== request) return
      offline.value = data.rounds
      rounds.value = data.rounds
      unavailable.value = data.unavailable
      points.value = data.rounds.map(b => trendPoint(b, scenario.value))
    } else {
      const data = await loadTrends(scenario.value)
      if (ticket !== request) return
      rounds.value = data.rounds
      points.value = data.points
    }
    if (!rounds.value.length) error.value = '暂无可读取的已完成批次。请先运行评测，再刷新。'
  } catch {
    if (ticket === request) error.value = '无法读取评测轮次，请检查本机服务及 R3 接口。'
  } finally {
    if (ticket === request) loading.value = false
  }
}
watch(scenario, load, { immediate: true })
const retry = ref(0)
watch([loading, baseline, selected, scenario, () => route.query.snapshot, retry], async (_, __, invalidate) => {
  if (sample) return
  const current = snapshot.value
  if (current && route.query.snapshot === current.snapshotId && current.scenario === scenario.value &&
    current.baseline.batchId === baseline.value?.batchId && current.experiment.batchId === selected.value?.batchId) return
  snapshot.value = null
  comparisonError.value = ''
  comparing.value = false
  if (loading.value || error.value || !baseline.value || !selected.value) return
  let stale = false
  invalidate(() => { stale = true })
  comparing.value = true
  try {
    const id = typeof route.query.snapshot === 'string' ? route.query.snapshot : undefined
    const data = await loadSnapshot(baseline.value.batchId, selected.value.batchId, scenario.value, id)
    if (stale) return
    snapshot.value = data
    // Keep the exact pair and snapshot through a refresh, even after a retest adds another run.
    if (!id) void router.replace({ query: { ...route.query, ...pairQuery.value } })
  } catch (e) {
    if (!stale) comparisonError.value = e instanceof Error ? e.message : '无法读取实验快照。'
  } finally {
    if (!stale) comparing.value = false
  }
})
watch(key, () => { notice.value = '' })
async function startRetest() {
  const target = key.value
  if (!analysis.value || busy.value) return
  busy.value = true
  notice.value = ''
  try {
    const r = await retest(sample, analysis.value.baseline.batchId, analysis.value.experiment.batchId,
      drops.value, filter.value, analysis.value.snapshotId)
    results.value[target] = [r, ...(results.value[target] ?? [])]
  } catch (e) {
    if (target === key.value) notice.value = e instanceof Error ? e.message : '复测失败，请稍后重试。'
  } finally { busy.value = false }
}
async function download() {
  if (!analysis.value || loadingExport.value) return
  const data = analysis.value
  loadingExport.value = true
  notice.value = ''
  try {
    const { downloadReport } = await import('@/api/report')
    await downloadReport(data, sample)
  } catch {
    if (data !== analysis.value) return
    notice.value = 'Word 报告下载失败，请检查浏览器下载权限后重试。'
  } finally { loadingExport.value = false }
}
</script>

<template>
  <div class="lab">
    <header class="lab-head">
      <div>
        <h1>{{ report ? '调优报告' : '对比实验与趋势' }}</h1>
        <p>{{ report ? '按共同有效题复算，可回查两轮原始记录。' : '查看各轮表现，定位配置变更后得分下降的题目。' }}</p>
      </div>
      <div v-if="analysis" class="actions">
        <RouterLink class="btn btn-quiet" :to="{ name: report ? 'experiments' : 'report', query: pairQuery }">
          {{ report ? '返回对比实验' : '预览调优报告' }} →
        </RouterLink>
        <button v-if="report" type="button" class="btn" :disabled="loadingExport" @click="download">
          {{ loadingExport ? '正在生成…' : '下载 Word 报告' }}
        </button>
      </div>
    </header>
    <div v-if="loading" role="status">正在读取评测轮次…</div>
    <div v-else-if="error" class="alert" role="alert">{{ error }} <button class="btn btn-quiet" @click="load">刷新</button></div>
    <template v-else-if="selected">
      <div v-if="unavailable.length" class="alert">以下批次暂不可读，未纳入趋势和比较：{{ unavailable.join('、') }}</div>
      <div v-if="report && notice" class="alert" role="alert">{{ notice }}</div>
      <section class="controls card">
        <label>基线轮次
          <select aria-label="基线轮次" :value="baseline?.batchId" @change="choose('base', $event)">
            <option v-for="b in rounds" :key="b.batchId" :value="b.batchId" :title="b.batchId" :disabled="b === selected">
              {{ roundLabel(b) }}
            </option>
          </select>
        </label>
        <button v-if="baseline" class="swap" aria-label="交换两轮" title="交换两轮" @click="router.replace({ query: {
          ...pairQuery, base: selected.batchId, experiment: baseline.batchId, focus: baseline.batchId, snapshot: undefined } })">⇄</button>
        <label>实验轮次
          <select aria-label="实验轮次" :value="selected.batchId" @change="choose('experiment', $event)">
            <option v-for="b in rounds" :key="b.batchId" :value="b.batchId" :title="b.batchId" :disabled="b === baseline">
              {{ roundLabel(b) }}
            </option>
          </select>
        </label>
        <label>评测场景
          <select aria-label="评测场景" :value="scenario" @change="choose('scenario', $event)">
            <option v-for="s in scenarios" :key="s" :value="s">{{ s === 'all' ? '全部场景' : scenarioLabel(s) }}</option>
          </select>
        </label>
      </section>
      <section v-if="!report && focus" class="card trend">
        <div>
          <div class="section-head"><h2>多轮趋势</h2><span>均值 0–1　缺值断开</span></div>
          <TrendChart :points="points" :active="active" @select="set('focus', rounds[$event].batchId)" />
          <p>轮次下方按图例顺序列出有效题数。点击节点查看配置。</p>
        </div>
        <aside>
          <div class="section-head"><h2>第 {{ active+1 }} 轮</h2>
            <RouterLink :to="summaryLink(focus)">查看单轮 ↗</RouterLink>
          </div>
          <b class="mono">{{ focus.batchId }}</b>
          <p>{{ new Date(focus.createdAt).toLocaleString('zh-CN') }}</p>
          <dl>
            <dt>题集版本</dt><dd>{{ focus.datasetVersion }}</dd>
            <dt>索引版本</dt><dd>{{ focus.indexVersion }}</dd>
            <dt>生效配置</dt><dd>{{ settingsLine(focus) }}</dd>
            <dt>排名阶段</dt><dd>{{ focus.settings?.stage ?? '未知' }}</dd>
            <dt>执行失败</dt><dd>{{ points[active].failed }} 题</dd>
          </dl>
          <div v-for="m in points[active].metrics" :key="m.key" class="readout">
            <span>{{ m.label }}</span><b>{{ fmt(m.average) }}</b><small>{{ m.validCount }} 题</small>
          </div>
        </aside>
      </section>
      <p v-if="comparing" role="status">正在读取实验快照…</p>
      <p v-else-if="comparisonError" class="alert" role="alert">{{ comparisonError }} <button class="btn btn-quiet" @click="retry++">重试</button></p>
      <p v-else-if="!analysis">至少需要两个已完成的轮次才能对比。</p>
      <template v-else>
        <section class="card comparison">
          <div class="section-head">
            <h2>{{ report ? '配置与评测结果' : '共同有效题对比' }}</h2>
            <span class="factor">{{ analysis.factor }}　/　{{ scene }}</span>
          </div>
          <p v-if="analysis.snapshotId" class="cut">实验快照 {{ analysis.snapshotId }}</p>
          <div class="configs">
            <div v-for="b in [analysis.baseline, analysis.experiment]" :key="b.batchId">
              <RouterLink :to="summaryLink(b)">{{ b.batchId === selected.batchId ? '实验' : '基线' }}　{{ b.batchId }} ↗</RouterLink>
              <p>{{ settingsLine(b) }}</p>
              <small>{{ b.datasetVersion }}　{{ b.indexVersion }}　{{ b.settings?.stage ?? '阶段未知' }}</small>
            </div>
          </div>
          <p v-for="w in analysis.warnings" :key="w" class="alert" role="status">{{ w }}</p>
          <p v-if="analysis.baseline.k !== analysis.experiment.k" class="cut">检索按共同 k = {{ analysis.cut }} 复算。单题明细保留原轮次的计分位置和归因。</p>
          <div class="scroll"><table class="comparison-table">
            <thead><tr><th>指标</th><th>基线</th><th>实验</th><th>差值</th><th>共同有效</th><th>排除明细</th></tr></thead>
            <tbody>
              <tr v-for="r in analysis.rows" :key="r.key">
                <th>{{ r.label.replace('@k', '@' + analysis.cut) }}</th>
                <td>{{ fmt(r.baseline) }}</td><td>{{ fmt(r.experiment) }}</td>
                <td :class="{ up: (r.delta ?? 0)>0, down: (r.delta ?? 0)<0 }">{{ signed(r.delta) }}</td>
                <td>{{ r.count }} 题</td>
                <td>
                  <details v-if="r.exclusions.length" :open="report">
                    <summary>{{ r.exclusions.length }} 题</summary>
                    <p v-for="x in r.exclusions" :key="x.id">{{ x.id }}　{{ x.reason }}</p>
                  </details><span v-else>无排除</span>
                </td>
              </tr>
            </tbody>
          </table></div>
        </section>
        <section v-if="report" class="card">
          <h2>代表性案例</h2>
          <div v-for="(rows, kind) in { 改善: analysis.gains, 退步: analysis.drops }" :key="kind" class="examples">
            <b>{{ kind }}</b><p v-if="!rows.length">没有符合条件的题目</p>
            <div v-for="c in representative(rows)" :key="c.key+c.id" class="example">
              <RouterLink :to="caseLink(analysis.experiment,c)">{{ c.id }} ↗</RouterLink>
              <span>{{ c.label.replace('@k', '@' + analysis.cut) }}</span>
              <RouterLink :to="caseLink(analysis.baseline,c)">{{ fmt(c.before) }}</RouterLink> →
              <RouterLink :to="caseLink(selected,c)">{{ fmt(c.after) }}</RouterLink>
              <CauseBadge v-if="kind === '退步' || analysis.snapshotId" :cause="c.cause" />
            </div>
          </div>
        </section>
        <section v-if="report" class="card conclusions">
          <h2>限制与结论</h2>
          <p v-if="sample">合成样例仅用于演示，不能据此判断实际服务表现。</p>
          <p v-for="line in analysis.limits" :key="line">{{ line }}</p>
          <strong>{{ analysis.conclusion }}</strong>
        </section>
        <section v-else class="card">
          <div class="section-head">
            <h2>退步题复测</h2>
            <div class="actions">
              <select aria-label="退步指标" :value="filter" @change="choose('metric', $event)">
                <option value="all">全部指标</option>
                <option v-for="m in metrics" :key="m.key" :value="m.key">{{ m.label }}</option>
              </select>
              <button class="btn" :disabled="!drops.length || busy" @click="startRetest">
                {{ busy ? '复测中…' : '发起复测' }}（{{ new Set(drops.map(c => c.id)).size }} 题）
              </button>
            </div>
          </div>
          <p v-if="notice" role="alert" class="alert">{{ notice }}</p>
          <p v-if="!drops.length">当前范围没有可复测的退步题。</p>
          <template v-else>
            <p>按题号去重复测。点击分数核查原始记录，复测结果单独保存。{{ sample ? '刷新页面将清除模拟结果。' : '' }}</p>
            <div class="scroll"><table class="drops">
              <thead><tr><th>题号</th><th>指标</th><th>基线</th><th>实验</th><th>差值</th><th>失败环节</th></tr></thead>
              <tbody><tr v-for="c in drops" :key="c.id+c.key">
                <th><RouterLink :to="caseLink(selected,c)">{{ c.id }} ↗</RouterLink></th><td>{{ c.label.replace('@k', '@' + analysis.cut) }}</td>
                <td><RouterLink :to="caseLink(analysis.baseline,c)">{{ fmt(c.before) }}</RouterLink></td>
                <td><RouterLink :to="caseLink(selected,c)">{{ fmt(c.after) }}</RouterLink></td>
                <td class="down">{{ signed(c.after - c.before) }}</td><td><CauseBadge :cause="c.cause" /></td>
              </tr></tbody>
            </table></div>
          </template>
          <div v-for="run in results[key]" :key="run.id" class="retest">
            <h3>三轮对照　{{ run.id }}</h3>
            <div class="scroll"><table>
              <thead><tr><th>题号</th><th>指标</th><th>基线</th><th>实验</th><th>复测</th><th>判定</th></tr></thead>
              <tbody><tr v-for="c in run.changes" :key="c.id+c.key">
                <th>{{ c.id }}</th><td>{{ c.label.replace('@k', '@' + analysis.cut) }}</td><td>{{ fmt(c.before) }}</td><td>{{ fmt(c.after) }}</td>
                <td>{{ fmt(c.score) }}</td>
                <td :class="{up:c.verdict==='已恢复',down:c.verdict==='仍退步'}">{{ c.verdict }}<p v-if="c.detail">{{ c.detail }}</p></td>
              </tr></tbody>
            </table></div>
          </div>
        </section>
      </template>
    </template>
  </div>
</template>

<style scoped>
.lab { display:flex; flex-direction:column; gap:16px; color:var(--ink-soft) }
.lab-head, .section-head, .actions, .example, .readout { display:flex; align-items:center; flex-wrap:wrap; gap:10px }
.lab-head, .section-head { justify-content:space-between }
h1,h2,h3 { color:var(--ink); line-height:1.35; margin:0 }
h1 { font-size:26px; letter-spacing:-.03em }
h2 { font-size:16px }
h3 { font-size:15px; margin-top:22px }
p { color:var(--muted); font-size:13px; margin:6px 0 0 }
small, .section-head > span, .trend p { color:var(--subtle); font-size:12px }
section.card { padding:20px 22px; min-width:0 }
section.controls { display:flex; flex-wrap:wrap; align-items:end; gap:14px; padding-block:16px }
label { flex:1 1 200px; min-width:0; font-size:12px; font-weight:600; color:var(--muted) }
label:last-child { flex:0.6 1 140px }
select, .swap { padding:7px 10px; min-height:36px; background:var(--surface); border:1px solid var(--line-strong);
  border-radius:7px; font-size:13px; color:var(--ink) }
label select { width:100%; display:block; margin-top:5px }
.swap { color:var(--brand); font-size:19px; padding-block:1px }
.trend { display:grid; grid-template-columns:minmax(0,1fr) minmax(265px,27%); gap:22px }
aside { padding-left:22px; border-left:1px solid var(--line); min-width:0; overflow-wrap:anywhere }
.mono { display:block; margin-top:10px; font:600 13px var(--font-mono) }
dl { display:grid; grid-template-columns:66px auto; font-size:12px; gap:6px; margin:12px 0; padding:12px 0; border-block:1px solid var(--line) }
dt { color:var(--subtle) }
dd { margin:0 }
.readout { margin-top:5px; font-size:12px }
.readout b { margin-left:auto; font-family:var(--font-mono) }
.readout small { width:44px; text-align:right }
a:not(.btn), summary { color:var(--brand); font-weight:600; cursor:pointer; font-size:13px }
a:not(.btn):hover, summary:hover { text-decoration:underline }
.configs { display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); gap:18px; margin:16px 0; overflow-wrap:anywhere }
.configs div { padding-left:12px; border-left:3px solid var(--brand) }
.configs div + div { border-color:var(--accent-blue) }
.configs p { margin:3px 0 }
.alert { background:var(--tone-zero-bg); color:var(--tone-zero-fg); padding:9px 12px; border-radius:6px; overflow-wrap:anywhere }
.cut { color:var(--muted) }
.scroll { overflow-x:auto; margin-top:14px }
table { border-collapse:collapse; width:100%; min-width:640px; font-size:13px; text-align:left; table-layout:fixed }
thead { background:var(--surface-soft); font-size:12px; color:var(--muted) }
th, td { padding:10px; border-bottom:1px solid var(--line); overflow-wrap:anywhere; vertical-align:top }
th:first-child { width:17% }
th:last-child { width:24% }
td { font-variant-numeric:tabular-nums }
.up, .down { font-weight:650 }
.up { color:var(--tone-valid-fg) }
.down { color:var(--tone-failed-fg) }
.examples { margin-top:15px }
.example { padding:9px 0; border-bottom:1px solid var(--line) }
.example span:first-of-type { min-width:115px }
.conclusions strong { display:block; margin-top:12px; color:var(--brand-dark) }
@media(max-width:960px) {
  .trend { grid-template-columns:minmax(0,1fr) }
  aside { border:none; padding:0 }
  .configs { grid-template-columns:1fr }
  section.card { padding:15px }
}
</style>
