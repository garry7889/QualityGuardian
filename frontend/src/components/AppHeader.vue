<script setup lang="ts">
import { computed } from 'vue'
import { RouterLink, useRoute } from 'vue-router'
import { dataSourceLabel } from '@/api'

const route = useRoute()
const sourceLabel = dataSourceLabel

const isSummarySection = computed(
  () => route.name === 'dashboard' || route.name === 'case-detail' || route.path === '/',
)
</script>

<template>
  <header class="app-header">
    <div class="header-inner">
      <RouterLink to="/" class="brand" aria-label="QualityGuardian 首页">
        <span class="brand-mark" aria-hidden="true">
          <svg viewBox="0 0 48 48" role="img">
            <path
              d="M24 4.5 40 10v12.4c0 10.1-6.5 17.4-16 21.1C14.5 39.8 8 32.5 8 22.4V10L24 4.5Z"
              fill="currentColor"
            />
            <path
              d="m16.6 23.7 5 5 9.8-10.7"
              fill="none"
              stroke="#fff"
              stroke-linecap="round"
              stroke-linejoin="round"
              stroke-width="2.8"
            />
          </svg>
        </span>
        <span class="brand-copy">
          <strong>QualityGuardian</strong>
          <small>质量卫士</small>
        </span>
      </RouterLink>

      <nav class="header-nav" aria-label="主要导航">
        <RouterLink :to="{ path: '/', query: route.path === '/' ? route.query : {} }" class="nav-tab" :class="{ 'is-active': isSummarySection }">
          单轮汇总
        </RouterLink>
        <template v-if="route.path === '/'">
          <RouterLink class="nav-tab" :to="{ path: '/', query: route.query, hash: '#comparison' }">场景对比</RouterLink>
          <RouterLink class="nav-tab" :to="{ path: '/', query: route.query, hash: '#cases' }">逐题列表</RouterLink>
        </template>
        <RouterLink v-for="tab in [{name:'experiments', label:'对比实验与趋势'}, {name:'report', label:'调优报告'}]"
          :key="tab.name" :to="{ name: tab.name, query: isSummarySection ? {} : route.query }"
          class="nav-tab" :class="{ 'is-active': route.name === tab.name }">{{ tab.label }}</RouterLink>
      </nav>

      <div class="header-meta">
        <span class="source-chip" title="当前前端数据源模式">
          <span class="source-dot" aria-hidden="true" />
          {{ sourceLabel }}
        </span>
      </div>
    </div>
  </header>
</template>

<style scoped>
.app-header {
  position: sticky;
  top: 0;
  z-index: 30;
  background: rgba(255, 255, 255, 0.94);
  border-bottom: 1px solid var(--line);
  backdrop-filter: blur(12px);
}
.header-inner {
  width: min(1440px, calc(100% - 48px));
  min-height: 58px;
  margin: 0 auto;
  display: flex;
  align-items: center;
  gap: 24px;
}
.brand {
  display: inline-flex;
  align-items: center;
  gap: 10px;
  flex: 0 0 auto;
}
.brand-mark {
  width: 32px;
  height: 32px;
  color: var(--brand);
}
.brand-mark svg {
  display: block;
  width: 100%;
  height: 100%;
}
.brand-copy {
  display: flex;
  align-items: baseline;
  gap: 8px;
  line-height: 1.2;
}
.brand-copy strong {
  color: var(--ink);
  font-size: 16px;
  font-weight: 700;
  letter-spacing: -0.02em;
}
.brand-copy small {
  color: var(--subtle);
  font-size: 12px;
  font-weight: 500;
}
.header-nav {
  display: flex;
  align-items: center;
  gap: 6px;
  padding-left: 20px;
  border-left: 1px solid var(--line);
}
.nav-tab {
  position: relative;
  display: inline-flex;
  align-items: center;
  padding: 6px 12px;
  border-radius: var(--radius-sm);
  color: var(--muted);
  font-size: 13px;
  font-weight: 600;
  transition:
    background 150ms ease,
    color 150ms ease;
}
.nav-tab:hover {
  background: var(--surface-soft);
  color: var(--ink);
}
.nav-tab.is-active {
  background: var(--brand-soft);
  color: var(--brand-dark);
}
.header-meta {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-left: auto;
}
.source-chip {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  border-radius: 999px;
  padding: 5px 11px;
  font-size: 12px;
  font-weight: 500;
  border: 1px solid var(--line);
  background: var(--surface-soft);
  color: var(--muted);
  white-space: nowrap;
}
.source-dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: var(--tone-valid-dot);
  box-shadow: 0 0 0 3px rgba(22, 163, 74, 0.14);
}
@media (max-width: 960px) {
  .header-inner {
    width: min(100% - 28px, 1440px);
    gap: 12px;
  }
  .header-inner { flex-wrap: wrap; padding-block: 8px; }
  .header-nav { order: 3; width: 100%; overflow-x: auto; border: none; padding: 0; }
  .nav-tab { white-space: nowrap; padding: 5px 8px; }
  .brand-copy small {
    display: none;
  }
}
@media (max-width: 520px) {
  .source-chip {
    padding: 4px 9px;
    font-size: 11px;
  }
}
</style>
