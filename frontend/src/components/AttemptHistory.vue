<script setup lang="ts">
import { onMounted, ref } from 'vue'
import type { Attempt } from '@/domain/judgment'
import { qualityApi } from '@/api'

const props = defineProps<{ batchId: string; caseId: string }>()
const rows = ref<Attempt[]>([])
const error = ref('')
const labels: Record<string, string> = {
  failed: '失败', pending: '执行中', skipped: '跳过', succeeded: '成功', pending_check: '待核验',
  answered: '已回答', refused: '已拒答', processed: '已处理并补录', not_received: '确认未受理',
}
onMounted(async () => {
  try {
    rows.value = await qualityApi.history(props.batchId, props.caseId)
  } catch {
    error.value = '读取尝试记录失败，请刷新明细。'
  }
})
</script>
<template>
  <section v-if="rows.length || error" class="attempts">
    <h3>执行记录 · {{ rows.length }} 次尝试</h3>
    <p v-if="error" role="alert">{{ error }}</p>
    <div v-for="a in rows" :key="a.group + '-' + a.sequence">
      <strong>第 {{ a.group }} 组 · 第 {{ a.sequence }} 次</strong>
      <b :class="{ failed: a.status === 'failed' }">{{ labels[a.status] ?? a.status }}</b>
      <span>{{ a.duration == null ? '耗时未知' : a.duration + ' ms' }}</span>
      <span v-if="a.error">原始异常 · {{ a.error }}</span>
      <span v-if="a.resolution">核验 · {{ labels[a.resolution] ?? a.resolution }}</span>
      <code>{{ a.requestId }}</code>
    </div>
  </section>
</template>
<style scoped>
.attempts { border-top:1px solid var(--line); margin-top:20px; font-size:12px; color:var(--muted) }
h3 { font-size:15px; color:var(--ink) }
div { display:flex; gap:6px 12px; flex-wrap:wrap; padding:8px 0 }
b { color:var(--brand) }
.failed { color:var(--tone-failed-fg) }
code { flex-basis:100%; color:var(--subtle); overflow-wrap:anywhere }
</style>
