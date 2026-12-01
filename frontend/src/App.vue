<template>
  <div class="shell">
    <header class="topbar">
      <div class="brand">
        <div class="brand-mark">
          <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor"
               stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
            <path d="M12 3l7 3v6c0 4.2-2.9 7.6-7 9-4.1-1.4-7-4.8-7-9V6l7-3z" />
            <path d="M9 12l2 2 4-4" />
          </svg>
        </div>
        <div>
          <h1>敏感文件安全擦除与销毁验证</h1>
          <p>多轮覆写 · 哈希链销毁证明 · 审计留痕 · 仅限本地模拟数据</p>
        </div>
      </div>
      <div class="status" :title="healthText">
        <span class="dot" :class="health"></span>
        {{ healthText }}
      </div>
    </header>

    <nav class="steps">
      <button
        v-for="(tab, i) in TABS"
        :key="tab.id"
        class="step"
        :class="{ active: store.activeTab === tab.id, done: stepState(tab.id) === 'done' }"
        @click="go(tab.id)"
      >
        <span class="step-idx">{{ stepState(tab.id) === 'done' ? '✓' : i + 1 }}</span>
        <span class="step-txt">
          <b>{{ tab.label }}</b>
          <small>{{ subtitle(tab) }}</small>
        </span>
      </button>
    </nav>

    <main>
      <keep-alive>
        <component :is="currentPanel" />
      </keep-alive>
    </main>

    <footer class="muted" style="margin-top:22px;text-align:center;font-size:12px">
      SecureWipe · 数据安全课程项目 · 擦除不可恢复，请只对测试目录操作
    </footer>
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import api from './api.js'
import { TABS, go, stepState, store } from './store.js'
import { formatBytes } from './utils/format.js'
import ScanPanel from './components/ScanPanel.vue'
import ErasePanel from './components/ErasePanel.vue'
import RecordsPanel from './components/RecordsPanel.vue'
import AuditPanel from './components/AuditPanel.vue'

const panels = { scan: ScanPanel, erase: ErasePanel, records: RecordsPanel, audit: AuditPanel }
const currentPanel = computed(() => panels[store.activeTab] || ScanPanel)

const health = ref('')
const healthText = ref('检查后端连接…')

onMounted(async () => {
  try {
    const h = await api.health()
    health.value = 'ok'
    healthText.value = `后端在线 · v${h.version}`
  } catch {
    health.value = 'bad'
    healthText.value = '后端离线（python main.py serve）'
  }
})

function subtitle(tab) {
  if (tab.id === 'scan') {
    return store.scan ? `${store.scan.files.length} 个文件 · ${formatBytes(store.scan.total_size)}` : tab.hint
  }
  if (tab.id === 'erase') {
    return store.selected.length ? `已选 ${store.selected.length} 个文件` : tab.hint
  }
  if (tab.id === 'records') {
    const n = store.lastTask?.records?.length
    return n ? `本次生成 ${n} 条记录` : tab.hint
  }
  return tab.hint
}
</script>
