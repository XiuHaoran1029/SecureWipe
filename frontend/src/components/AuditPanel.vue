<template>
  <section>
    <h2>审计日志</h2>
    <p class="hint">查看操作审计事件，支持按类型/操作者过滤与导出。</p>

    <div class="row">
      <select v-model="action">
        <option value="">全部类型</option>
        <option value="scan">scan</option>
        <option value="erase">erase</option>
        <option value="verify">verify</option>
        <option value="export">export</option>
      </select>
      <input v-model="operator" placeholder="操作者（可选）" />
      <button @click="load">查询</button>
      <a href="/api/audit/export?format=jsonl" download>导出 JSONL</a>
      <a href="/api/audit/export?format=csv" download>导出 CSV</a>
    </div>

    <table v-if="events.length">
      <thead>
        <tr><th>时间</th><th>类型</th><th>结果</th><th>目标</th><th>详情</th></tr>
      </thead>
      <tbody>
        <tr v-for="(e, i) in events" :key="i">
          <td>{{ e.timestamp }}</td>
          <td>{{ e.action }}</td>
          <td :class="e.result === 'success' ? 'ok' : 'bad'">{{ e.result }}</td>
          <td>{{ e.target }}</td>
          <td>{{ e.detail || '' }}</td>
        </tr>
      </tbody>
    </table>
    <p v-else-if="loaded">无审计事件。</p>
  </section>
</template>

<script setup>
// 成员 D：完善分页、时间格式化、颜色标记
import { ref } from 'vue'
import api from '../api.js'

const action = ref('')
const operator = ref('')
const events = ref([])
const loaded = ref(false)

async function load() {
  const params = { limit: 200 }
  if (action.value) params.action = action.value
  if (operator.value) params.operator = operator.value
  events.value = await api.audit(params)
  loaded.value = true
}
load()
</script>

<style scoped>
.row { display: flex; gap: 12px; margin: 12px 0; align-items: center; }
input, select { padding: 8px; border: 1px solid #dfe6e9; border-radius: 6px; }
button, a { padding: 8px 16px; border-radius: 6px; border: 1px solid #dfe6e9; background: #fff; cursor: pointer; text-decoration: none; color: inherit; font-size: 0.9rem; }
table { width: 100%; border-collapse: collapse; font-size: 0.82rem; }
th, td { text-align: left; padding: 6px 8px; border-bottom: 1px solid #f1f2f6; }
.ok { color: #00b894; }
.bad { color: #d63031; }
</style>
