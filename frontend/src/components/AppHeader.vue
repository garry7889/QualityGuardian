<script setup lang="ts">
import { RouterLink } from 'vue-router'
import { dataSourceLabel } from '@/api'

const sourceLabel = dataSourceLabel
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
          <small>质量卫士 · R1 单轮评估</small>
        </span>
      </RouterLink>

      <nav class="header-nav" aria-label="主要导航">
        <RouterLink to="/" class="nav-link">单轮汇总</RouterLink>
        <span class="nav-note">离线最小闭环</span>
      </nav>

      <div class="header-meta">
        <span class="source-chip"><span class="source-dot" />{{ sourceLabel }}</span>
        <span class="task-chip">R1 · FE</span>
      </div>
    </div>
  </header>
</template>

<style scoped>
.app-header {
  position: sticky;
  top: 0;
  z-index: 30;
  background: rgba(255, 255, 255, 0.96);
  border-bottom: 1px solid var(--line);
  backdrop-filter: blur(12px);
}
.header-inner {
  width: min(1440px, calc(100% - 48px));
  min-height: 72px;
  margin: 0 auto;
  display: flex;
  align-items: center;
  gap: 30px;
}
.brand {
  display: inline-flex;
  align-items: center;
  gap: 12px;
  flex: 0 0 auto;
}
.brand-mark {
  width: 38px;
  height: 38px;
  color: var(--brand);
}
.brand-mark svg {
  display: block;
  width: 100%;
  height: 100%;
}
.brand-copy {
  display: flex;
  flex-direction: column;
  line-height: 1.15;
}
.brand-copy strong {
  color: var(--ink);
  font-size: 18px;
  letter-spacing: -0.02em;
}
.brand-copy small {
  margin-top: 4px;
  color: var(--muted);
  font-size: 11px;
  letter-spacing: 0.04em;
}
.header-nav {
  display: flex;
  align-items: center;
  gap: 14px;
  padding-left: 24px;
  border-left: 1px solid var(--line);
}
.nav-link {
  color: var(--ink);
  font-weight: 650;
  font-size: 14px;
}
.nav-link.router-link-active {
  color: var(--brand);
}
.nav-note {
  color: #98a2b3;
  font-size: 12px;
}
.header-meta {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-left: auto;
}
.source-chip,
.task-chip {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  border-radius: 999px;
  padding: 6px 11px;
  font-size: 12px;
  border: 1px solid var(--line);
  color: var(--muted);
  white-space: nowrap;
}
.source-dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: #12a150;
  box-shadow: 0 0 0 3px rgba(18, 161, 80, 0.12);
}
.task-chip {
  color: var(--brand);
  border-color: #b8d9dc;
  background: #eef9f9;
  font-weight: 700;
  letter-spacing: 0.04em;
}
@media (max-width: 850px) {
  .header-inner {
    gap: 14px;
  }
  .header-nav {
    display: none;
  }
  .brand-copy small {
    display: none;
  }
}
@media (max-width: 580px) {
  .header-inner {
    width: min(100% - 28px, 1440px);
    min-height: 62px;
  }
  .header-meta .task-chip {
    display: none;
  }
  .source-chip {
    padding: 5px 8px;
    font-size: 11px;
  }
}
</style>
