<script setup lang="ts">
import { computed, nextTick, ref } from 'vue'
import EmptyState from '@/components/EmptyState.vue'

const props = defineProps<{
  sourceText: string | null
  sourceFile: string | null
  selectedChunkId: string | null
  selectedChunkText: string | null
}>()

interface TextPart {
  text: string
  highlighted: boolean
}

const sectionEl = ref<HTMLElement | null>(null)
const markEl = ref<HTMLElement | null>(null)
const pulsing = ref(false)
let pulseTimer: ReturnType<typeof setTimeout> | null = null

const parts = computed<TextPart[]>(() => {
  const source = props.sourceText
  if (!source) return []
  const needle = props.selectedChunkText
  if (!needle) return [{ text: source, highlighted: false }]
  const offset = source.indexOf(needle)
  if (offset < 0) return [{ text: source, highlighted: false }]
  return [
    { text: source.slice(0, offset), highlighted: false },
    { text: needle, highlighted: true },
    { text: source.slice(offset + needle.length), highlighted: false },
  ].filter((part) => part.text.length > 0)
})

async function scrollToHighlight(): Promise<void> {
  await nextTick()
  const target = markEl.value ?? sectionEl.value
  if (target && typeof target.scrollIntoView === 'function') {
    target.scrollIntoView({ behavior: 'smooth', block: 'nearest' })
  }
  pulsing.value = false
  await nextTick()
  pulsing.value = true
  if (pulseTimer) clearTimeout(pulseTimer)
  pulseTimer = setTimeout(() => {
    pulsing.value = false
  }, 950)
}

defineExpose({ scrollToHighlight })
</script>

<template>
  <section ref="sectionEl" class="card original-card">
    <div class="original-heading">
      <h2>原文回查</h2>
      <span v-if="selectedChunkId" class="highlight-chip">
        高亮块 {{ selectedChunkId }}
      </span>
    </div>

    <div v-if="sourceText" class="source-window">
      <div class="source-toolbar">
        <span class="toolbar-label">
          <svg viewBox="0 0 16 16" aria-hidden="true">
            <path
              d="M4 2.5h5.5L13 6v7.5H4V2.5Z"
              fill="none"
              stroke="currentColor"
              stroke-width="1.35"
              stroke-linejoin="round"
            />
            <path
              d="M9.5 2.5V6H13"
              fill="none"
              stroke="currentColor"
              stroke-width="1.35"
              stroke-linejoin="round"
            />
          </svg>
          {{ sourceFile ?? '语料全文' }}
        </span>
        <span class="toolbar-hint">点击左侧参考块、排名或引用即可定位</span>
      </div>
      <pre class="source-text"><template v-for="(part, index) in parts" :key="index"><mark
        v-if="part.highlighted"
        ref="markEl"
        class="source-mark"
        :class="{ 'is-pulsing': pulsing }"
      >{{ part.text }}</mark><span v-else>{{ part.text }}</span></template></pre>
    </div>
    <EmptyState
      v-else
      compact
      title="原文未提供"
      description="当前批次没有附带回查原文，不能根据分块编号自行拼接正文。"
    />
  </section>
</template>

<style scoped>
.original-card {
  padding: 20px 22px;
  display: flex;
  flex-direction: column;
}
.original-heading {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 14px;
}
.original-heading h2 {
  margin: 0;
  color: var(--ink);
  font-size: 15px;
  font-weight: 600;
}
.highlight-chip {
  border: 1px solid var(--tone-zero-border);
  border-radius: var(--radius-xs);
  padding: 2px 8px;
  background: var(--tone-zero-bg);
  color: var(--tone-zero-fg);
  font-size: 12px;
  font-weight: 600;
}
.source-window {
  overflow: hidden;
  border: 1px solid var(--line);
  border-radius: var(--radius);
  background: var(--surface-soft);
}
.source-toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 6px 12px;
  padding: 9px 14px;
  border-bottom: 1px solid var(--line);
  background: var(--surface-muted);
}
.toolbar-label {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  color: var(--ink-soft);
  font-family: var(--font-mono);
  font-size: 12px;
  font-weight: 600;
}
.toolbar-label svg {
  width: 14px;
  height: 14px;
  color: var(--brand);
  flex: 0 0 auto;
}
.toolbar-hint {
  color: var(--subtle);
  font-size: 12px;
}
.source-text {
  max-height: calc(100vh - 210px);
  min-height: 280px;
  margin: 0;
  padding: 16px 18px 20px;
  overflow: auto;
  color: var(--ink-soft);
  font-family: var(--font-mono);
  font-size: 13px;
  line-height: 1.85;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}
.source-mark {
  border-radius: 4px;
  padding: 2px 3px;
  background: #fef08a;
  color: #713f12;
  box-shadow: 0 0 0 2px #fef08a;
  transition: box-shadow 250ms ease;
}
.source-mark.is-pulsing {
  animation: mark-pulse 900ms ease-out;
}
@keyframes mark-pulse {
  0% {
    box-shadow:
      0 0 0 2px #fef08a,
      0 0 0 7px rgba(217, 119, 6, 0.35);
  }
  100% {
    box-shadow:
      0 0 0 2px #fef08a,
      0 0 0 0 rgba(217, 119, 6, 0);
  }
}
@media (max-width: 1080px) {
  .source-text {
    max-height: 420px;
    min-height: 180px;
  }
}
@media (max-width: 700px) {
  .original-card {
    padding: 16px;
  }
}
</style>
