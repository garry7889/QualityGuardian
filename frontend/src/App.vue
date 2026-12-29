<script setup lang="ts">
import AppHeader from '@/components/AppHeader.vue'
</script>

<template>
  <a class="skip-link" href="#main-content">跳到主要内容</a>
  <AppHeader />
  <main id="main-content" class="shell">
    <RouterView />
  </main>
</template>
