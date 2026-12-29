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
  min-height: 220px;
  padding: 28px 18px;
  color: var(--muted);
  text-align: center;
}
.empty-state.is-compact {
  min-height: 124px;
  padding: 16px 12px;
}
.empty-icon {
  width: 40px;
  height: 40px;
  color: #98a2b3;
}
.empty-icon svg {
  display: block;
  width: 100%;
  height: 100%;
}
.empty-state strong {
  color: var(--ink);
  font-size: 14px;
}
.empty-state p {
  margin: 0;
  max-width: 440px;
  font-size: 12px;
  line-height: 1.65;
}
</style>
