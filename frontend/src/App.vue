<template>
  <div class="app">
    <header>
      <h1>安全擦除与销毁验证工具</h1>
      <nav>
        <button
          v-for="tab in tabs"
          :key="tab.id"
          :class="{ active: currentTab === tab.id }"
          @click="currentTab = tab.id"
        >{{ tab.label }}</button>
      </nav>
    </header>

    <main>
      <!-- 成员 D：将各面板实现为独立组件 -->
      <ScanPanel v-if="currentTab === 'scan'" />
      <ErasePanel v-else-if="currentTab === 'erase'" />
      <RecordsPanel v-else-if="currentTab === 'records'" />
      <AuditPanel v-else-if="currentTab === 'audit'" />
      <section v-else class="placeholder">
        <p>面板「{{ currentTab }}」待成员 D 实现。</p>
      </section>
    </main>

    <footer>
      <small>数据安全课程项目 · 仅限本地测试环境使用模拟数据</small>
    </footer>
  </div>
</template>

<script setup>
import { ref } from 'vue'
import ScanPanel from './components/ScanPanel.vue'
import ErasePanel from './components/ErasePanel.vue'
import RecordsPanel from './components/RecordsPanel.vue'
import AuditPanel from './components/AuditPanel.vue'

const tabs = [
  { id: 'scan', label: '1. 扫描' },
  { id: 'erase', label: '2. 擦除' },
  { id: 'records', label: '3. 销毁证明' },
  { id: 'audit', label: '4. 审计日志' },
]
const currentTab = ref('scan')
</script>

<style>
* { box-sizing: border-box; margin: 0; padding: 0; }
body { font-family: system-ui, -apple-system, "Segoe UI", sans-serif; background: #f5f6fa; color: #2d3436; }
.app { max-width: 960px; margin: 0 auto; padding: 24px; }
header { display: flex; align-items: center; justify-content: space-between; margin-bottom: 20px; }
header h1 { font-size: 1.3rem; }
nav { display: flex; gap: 8px; }
nav button {
  padding: 8px 16px; border: 1px solid #dfe6e9; border-radius: 6px;
  background: #fff; cursor: pointer; font-size: 0.9rem;
}
nav button.active { background: #0984e3; color: #fff; border-color: #0984e3; }
main {
  background: #fff; border-radius: 10px; padding: 24px;
  min-height: 420px; box-shadow: 0 1px 4px rgba(0,0,0,0.06);
}
.placeholder { color: #636e72; padding: 40px; text-align: center; }
footer { margin-top: 16px; text-align: center; color: #b2bec3; }
</style>
