<script setup lang="ts">
import { causes, type Cause } from '@/domain/experiments'
defineProps<{ cause: Cause }>()
</script>
<template>
  <span class="cause" :class="cause">{{ causes[cause] }}</span>
</template>
<style scoped>
.cause { display:inline-block; font-size:12px; line-height:1.6; padding:2px 8px; border-radius:6px;
  color:var(--tone-na-fg); background:var(--tone-na-bg); font-weight:600 }
.retrieval_miss { color:var(--tone-missing-fg); background:var(--tone-missing-bg) }
.context_lost { color:var(--tone-pending-fg); background:var(--tone-pending-bg) }
.generation_omission { color:var(--tone-not-run-fg); background:var(--tone-not-run-bg) }
</style>
