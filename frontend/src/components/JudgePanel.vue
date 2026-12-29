<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { qualityApi } from '@/api'
import type { Judgment, Review } from '@/domain/judgment'
import { formatChartScore as format } from '@/charts/chartTheme'

const props = defineProps<{ data: Judgment; contexts: string[] | null }>()
const emit = defineEmits<{ locate: [index: number]; reload: [] }>()
const labels: Record<string, string> = {
  faithfulness: 'Faithfulness', relevancy: 'Relevancy', recall: 'Recall', precision: 'Precision',
  valid: '有效', failed: '评分失败', not_run: '未评分', not_applicable: '不适用', missing: '数据缺失',
}
const tool = computed(() => props.data.ragas)
const keys = ['faithfulness', 'relevancy', 'recall', 'precision'].filter(key => props.data.refs[key])
const selected = ref(keys[0])
const target = computed(() => props.data.refs[selected.value])
const records = ref<Review[]>([])
const conclusion = ref('同意')
const note = ref('')
const busy = ref(false)
const error = ref('')
const message = ref('')

// Match the judge's whitespace rule without changing either displayed string.
function hasQuote(context: string | undefined, quote: string | null) {
  const normalize = (text: string) => text.replace(/\s+/g, ' ').trim()
  const needle = normalize(quote ?? '')
  return !!context && !!needle && normalize(context).includes(needle)
}

watch(target, async (score, _, onCleanup) => {
  records.value = []
  note.value = error.value = message.value = ''
  if (!score) return
  let stale = false
  onCleanup(() => { stale = true })
  busy.value = true
  try {
    const result = await qualityApi.reviews(score.scoreId)
    if (!stale) records.value = result
  } catch {
    if (!stale) error.value = '复核记录读取失败，请刷新明细。'
  } finally {
    if (!stale) busy.value = false
  }
}, { immediate: true })

async function submit() {
  if (busy.value || !note.value.trim()) return
  busy.value = true
  error.value = message.value = ''
  try {
    const record = await qualityApi.review({
      ...target.value, conclusion: conclusion.value, note: note.value.trim(),
    })
    records.value.push(record)
    note.value = ''
    message.value = '已追加复核，原分未变。'
    try {
      records.value = await qualityApi.reviews(record.scoreId)
    } catch {
      error.value = '已保存，回查失败，请刷新明细。'
    }
  } catch (e) {
    error.value = e instanceof Error ? e.message : '提交失败，请核对复核记录。'
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <div class="judgment">
    <section v-if="data.faithfulness || data.relevancy || data.facts.length">
      <h3>原子事实与裁判理由</h3>
      <p v-if="data.faithfulness"><b>忠实度</b>　{{ data.faithfulness }}</p>
      <div v-for="(fact, i) in data.facts" :key="i" class="fact">
        <b :class="{ unsupported: !fact.supported }">{{ fact.supported ? '有依据' : '无依据' }}</b>
        {{ fact.statement }}
        <button v-if="fact.supported && fact.contextIndex != null &&
          hasQuote(contexts?.[fact.contextIndex], fact.quote)" type="button" class="locate"
          @click="emit('locate', fact.contextIndex)">
          上下文 {{ fact.contextIndex + 1 }} · 「{{ fact.quote }}」 ↗
        </button>
        <span v-else-if="fact.supported">引文无法定位</span>
      </div>
      <p v-if="data.relevancy"><b>相关性</b>　{{ data.relevancy }}</p>
    </section>
    <section v-if="tool" class="ragas">
      <h3>RAGAS 忠实度对照 <small>{{ tool.version }} · {{ labels[tool.status] ?? tool.status }}</small></h3>
      <div class="values">
        <span>本组分<strong>{{ format(tool.custom) }}</strong></span>
        <span>RAGAS<strong>{{ format(tool.value) }}</strong></span>
        <span>工具 − 本组<strong>{{ format(tool.delta) }}</strong></span>
      </div>
      <p v-if="tool.exclusion">未配对 · {{ tool.exclusion }}</p>
    </section>
    <section v-if="target">
      <h3>人工复核 <small>独立留痕 · 不修改模型分</small></h3>
      <form @submit.prevent="submit">
        <select v-model="selected" aria-label="复核指标" :disabled="busy">
          <option v-for="key in keys" :key="key" :value="key">{{ labels[key] }} · v{{ data.refs[key].revision }}</option>
        </select>
        <select v-model="conclusion" aria-label="复核结论" :disabled="busy">
          <option>同意</option><option>不同意</option><option>需进一步核实</option>
        </select>
        <textarea v-model="note" aria-label="复核备注" rows="2" required maxlength="4000" :disabled="busy"
          placeholder="写明判断依据或原文位置，请勿录入敏感信息" />
        <button class="btn" :disabled="busy || !note.trim()">追加复核</button>
        <span role="status">{{ message }}</span>
      </form>
      <p v-if="error" class="unsupported" role="alert">{{ error }}
        <button type="button" class="locate" @click="emit('reload')">刷新明细</button>
      </p>
      <p v-if="!records.length && !busy && !error">该指标暂无复核记录</p>
      <p v-for="r in records" :key="r.reviewId" class="record">
        <b>#{{ r.reviewId }} · {{ r.conclusion }}</b>　v{{ r.revision }}
        <small v-if="r.createdAt">{{ new Date(r.createdAt).toLocaleString('zh-CN') }}</small>
        <br>{{ r.note }}
      </p>
    </section>
  </div>
</template>

<style scoped>
.judgment { font-size:13px; line-height:1.6; color:var(--muted); overflow-wrap:anywhere }
section { border-top:1px solid var(--line); margin-top:15px; padding-top:12px }
h3 { font-size:14px; margin:0 0 8px; color:var(--ink) }
small { font-size:11px; color:var(--subtle); margin-left:8px; font-weight:500 }
p { margin:6px 0 0 }
b { color:var(--ink-soft) }
.fact { margin:6px 0 }
.fact b { color:var(--brand); margin-right:8px }
.unsupported, .fact .unsupported { color:var(--tone-failed-fg) }
.locate { display:block; color:var(--brand); background:none; padding:2px 0; border:none; text-align:left; font-size:12px }
.locate:hover { text-decoration:underline }
.values { display:grid; grid-template-columns:repeat(3,1fr); font-size:12px }
strong { display:block; font:600 17px var(--font-mono); color:var(--ink) }
form { display:flex; flex-wrap:wrap; align-items:center; gap:8px }
select, textarea { flex:1; min-width:0; border:1px solid var(--line-strong); border-radius:6px; padding:7px; font:inherit; color:var(--ink); background:white }
textarea { flex-basis:100%; resize:vertical }
.record { border-left:2px solid var(--brand-border); padding-left:10px; white-space:pre-wrap }
</style>
