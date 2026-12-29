<script setup lang="ts">
defineProps<{
  label: string
  tone: string
  dot?: boolean
}>()
</script>

<template>
  <span class="status-badge" :class="tone">
    <span v-if="dot" class="status-dot" aria-hidden="true" />
    {{ label }}
  </span>
</template>
