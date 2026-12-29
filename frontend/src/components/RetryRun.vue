<script setup lang="ts">
import { ref, onBeforeUnmount } from 'vue'
import { qualityApi } from '@/api'

const props = defineProps<{ id: string; failures: number; refresh: () => Promise<void> }>()
const busy = ref(false)
const acceptedId = ref('')
const message = ref('')
const groups = ref<Record<string, number>>({})
let stopped = false
onBeforeUnmount(() => { stopped = true })

async function pollProgress() {
  message.value = '正在查询重跑进度…'
  for (let i = 0; i < 120 && !stopped; i++) {
    const run = await qualityApi.progress(props.id)
    if (stopped) return
    message.value = '已处理 ' + run.processed + ' / ' + run.total + ' 题'
    if (run.processed === run.total || run.checks.length === run.total - run.processed) {
      message.value += ' · 正在刷新结果…'
      await props.refresh()
      acceptedId.value = ''
      message.value = run.checks.length ? '存在待核验请求' : '重跑完成，最终失败 ' + run.failed + ' 题'
      return
    }
    await new Promise(resolve => setTimeout(resolve, 1000))
  }
  message.value += ' · 查询超时，可恢复查询原任务。'
}

async function retry() {
  if (busy.value) return
  busy.value = true
  try {
    // 受理之后只恢复查询，直到批次刷新完成才允许新的 POST。
    if (!acceptedId.value) {
      groups.value = {}
      message.value = '正在提交重跑请求…'
      const operationId = crypto.randomUUID()
      groups.value = await qualityApi.retry(props.id, operationId)
      acceptedId.value = operationId
    }
    if (!stopped) await pollProgress()
  } catch (err) {
    message.value = acceptedId.value
      ? '重跑已受理，进度查询失败。请恢复查询，无需重新提交。'
      : err instanceof Error ? err.message : '重跑提交失败，请刷新批次。'
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <section v-if="failures || message" class="retry">
    <button v-if="acceptedId || failures" type="button" class="btn" :disabled="busy" @click="retry">
      {{ busy ? '正在重跑…' : acceptedId ? '恢复查询' : '仅重跑最终失败题（整批 ' + failures + ' 题）' }}
    </button>
    <span role="status">{{ message || '成功、跳过及仅裁判失败的题目不会重新提问。' }}</span>
    <span v-for="(group, id) in groups" :key="id">{{ id }} · 第 {{ group }} 组尝试</span>
  </section>
</template>

<style scoped>
.retry { display:flex; flex-wrap:wrap; align-items:center; gap:10px; font-size:12px; color:var(--muted) }
</style>
