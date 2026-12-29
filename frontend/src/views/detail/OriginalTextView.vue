<script setup lang="ts">
import { computed } from 'vue'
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
</script>

<template>
  <section class="card original-card">
    <div class="original-heading">
      <div>
        <span class="section-kicker">原文回查</span>
        <h2>语料原文</h2>
      </div>
      <div class="source-meta">
        <span v-if="sourceFile">{{ sourceFile }}</span>
        <span v-if="selectedChunkId" class="highlight-chip">
          当前高亮块 {{ selectedChunkId }}
        </span>
      </div>
    </div>

    <div v-if="sourceText" class="source-window">
      <div class="source-window-bar">
        <span class="window-dot" aria-hidden="true" />
        <span class="window-dot" aria-hidden="true" />
        <span class="window-dot" aria-hidden="true" />
        <small>按分块编号回查正文 · 选中参考块或排名块即可定位</small>
      </div>
      <pre class="source-text"><template v-for="(part, index) in parts" :key="index"><mark v-if="part.highlighted" class="source-mark">{{ part.text }}</mark><span v-else>{{ part.text }}</span></template></pre>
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
  padding: 20px 22px 22px;
}
.original-heading {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 16px;
  margin-bottom: 14px;
}
.section-kicker {
  color: #7c8999;
  font-size: 10px;
  font-weight: 800;
  letter-spacing: 0.11em;
  text-transform: uppercase;
}
.original-heading h2 {
  margin: 4px 0 0;
  color: var(--ink);
  font-size: 16px;
}
.source-meta {
  display: flex;
  flex-wrap: wrap;
  justify-content: flex-end;
  gap: 7px;
  color: #98a2b3;
  font-family: var(--font-mono);
  font-size: 10px;
}
.highlight-chip {
  border: 1px solid #f0d18c;
  border-radius: 6px;
  padding: 2px 6px;
  background: #fff8e8;
  color: #9a5b00;
  font-family: var(--font-sans);
  font-weight: 700;
}
.source-window {
  overflow: hidden;
  border: 1px solid #e3e9f0;
  border-radius: 11px;
  background: #fbfcfd;
}
.source-window-bar {
  display: flex;
  align-items: center;
  gap: 5px;
  padding: 9px 13px;
  border-bottom: 1px solid #e8edf3;
  background: #f5f8fa;
}
.source-window-bar small {
  margin-left: 7px;
  color: #98a2b3;
  font-size: 10px;
}
.window-dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: #d5dce5;
}
.window-dot:nth-child(2) {
  background: #d9c9a4;
}
.window-dot:nth-child(3) {
  background: #bfe0cf;
}
.source-text {
  max-height: 420px;
  margin: 0;
  padding: 18px 18px 20px;
  overflow: auto;
  color: #344054;
  font-family: var(--font-mono);
  font-size: 12px;
  line-height: 1.85;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}
.source-mark {
  border-radius: 3px;
  padding: 2px 0;
  background: #fff0b8;
  color: #6b4700;
  box-shadow: 0 0 0 2px #fff0b8;
}
@media (max-width: 700px) {
  .original-card {
    padding: 16px;
  }
  .original-heading {
    flex-direction: column;
  }
  .source-meta {
    justify-content: flex-start;
  }
}
</style>
