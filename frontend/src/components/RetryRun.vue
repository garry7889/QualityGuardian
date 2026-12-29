<script setup lang="ts">
import { ref, onBeforeUnmount } from 'vue'
import { qualityApi } from '@/api'
import { RetryRejected } from '@/api/httpApi'

const props = defineProps<{ id: string; failures: number; refresh: () => Promise<void> }>()
const busy = ref(false)
const operation = ref<{ id: string; accepted: boolean } | null>(null)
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
      operation.value = null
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
    // 组件按批次挂载。后端按批次和操作编号去重，回执丢失时必须原样重发。
    if (!operation.value) {
      groups.value = {}
      operation.value = { id: crypto.randomUUID(), accepted: false }
    }
    if (!operation.value.accepted) {
      message.value = '正在确认重跑请求…'
      groups.value = await qualityApi.retry(props.id, operation.value.id)
      operation.value.accepted = true
    }
    if (!stopped) await pollProgress()
  } catch (err) {
    if (operation.value?.accepted) {
      message.value = '重跑已受理，进度查询失败。请恢复查询，无需重新提交。'
    } else if (operation.value && !(err instanceof RetryRejected)) {
      message.value = '未收到重跑回执。确认时将沿用原编号，如请求未送达将启动本轮重跑。'
    } else {
      operation.value = null
      message.value = err instanceof Error ? err.message : '重跑提交失败，请刷新批次。'
    }
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <section v-if="failures || message" class="retry">
    <button v-if="operation || failures" type="button" class="btn" :disabled="busy" @click="retry">
      <template v-if="busy">处理中…</template>
      <template v-else-if="operation">{{ operation.accepted ? '恢复查询' : '确认重跑请求' }}</template>
      <template v-else>仅重跑最终失败题（整批 {{ failures }} 题）</template>
    </button>
    <span role="status">{{ message || '成功、跳过及仅裁判失败的题目不会重新提问。' }}</span>
    <span v-for="(group, id) in groups" :key="id">{{ id }} · 第 {{ group }} 组尝试</span>
  </section>
</template>

<style scoped>
.retry { display:flex; flex-wrap:wrap; align-items:center; gap:10px; font-size:12px; color:var(--muted) }
</style>
