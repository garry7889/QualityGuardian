<script setup lang="ts">
defineProps<{
  title: string
  description?: string
  compact?: boolean
}>()
</script>

<template>
  <div class="empty-state" :class="{ 'is-compact': compact }">
    <div class="empty-icon" aria-hidden="true">
      <svg viewBox="0 0 48 48" role="img">
        <path
          d="M12 7.5h18l7 7V40.5H12V7.5Z"
          fill="none"
          stroke="currentColor"
          stroke-width="2"
          stroke-linejoin="round"
        />
        <path d="M30 7.5v7h7" fill="none" stroke="currentColor" stroke-width="2" />
        <path d="M17 24h15M17 30h11" stroke="currentColor" stroke-width="2" stroke-linecap="round" />
      </svg>
    </div>
    <strong>{{ title }}</strong>
    <p v-if="description">{{ description }}</p>
  </div>
</template>

<style scoped>
.empty-state {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 8px;
  min-height: 196px;
  padding: 24px 18px;
  color: var(--muted);
  text-align: center;
}
.empty-state.is-compact {
  min-height: 120px;
  padding: 16px 12px;
}
.empty-icon {
  width: 36px;
  height: 36px;
  color: var(--subtle);
  opacity: 0.78;
}
.empty-icon svg {
  display: block;
  width: 100%;
  height: 100%;
}
.empty-state strong {
  color: var(--ink);
  font-size: 14px;
  font-weight: 650;
}
.empty-state p {
  margin: 0;
  max-width: 440px;
  color: var(--muted);
  font-size: 12.5px;
  line-height: 1.6;
}
</style>
