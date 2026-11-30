<template>
  <section>
    <h2>销毁证明</h2>
    <p class="hint">查看销毁记录、校验哈希链完整性、导出 JSON/CSV 报告。</p>

    <div class="row">
      <button @click="load">刷新</button>
      <button @click="verify">校验哈希链</button>
      <a href="/api/records/export?format=json" download>导出 JSON</a>
      <a href="/api/records/export?format=csv" download>导出 CSV</a>
    </div>

    <div v-if="verifyResult" :class="verifyResult.valid ? 'ok' : 'bad'">
      {{ verifyResult.valid ? '✓ 校验通过' : `✗ 校验失败（第 ${verifyResult.broken_at} 条）` }}
      — {{ verifyResult.detail }}
    </div>

    <table v-if="records.length">
      <thead>
        <tr><th>时间</th><th>文件</th><th>算法</th><th>SHA-256(前)</th><th>记录哈希</th></tr>
      </thead>
      <tbody>
        <tr v-for="(r, i) in records" :key="i">
          <td>{{ r.timestamp }}</td>
          <td>{{ r.file.path }}</td>
          <td>{{ r.file.algo }} ×{{ r.file.rounds }}</td>
          <td><code>{{ r.file.sha256_before.slice(0, 12) }}…</code></td>
          <td><code>{{ r.record_hash.slice(0, 12) }}…</code></td>
        </tr>
      </tbody>
    </table>
    <p v-else-if="loaded">暂无销毁记录。</p>
  </section>
</template>

<script setup>
// 成员 D：完善记录详情展开、分页、校验结果高亮
import { ref } from 'vue'
import api from '../api.js'

const records = ref([])
const loaded = ref(false)
const verifyResult = ref(null)

async function load() {
  records.value = await api.records()
  loaded.value = true
}
async function verify() {
  verifyResult.value = await api.verify({ records: records.value })
}
load()
</script>

<style scoped>
.row { display: flex; gap: 12px; margin: 12px 0; align-items: center; }
button, a { padding: 8px 16px; border-radius: 6px; border: 1px solid #dfe6e9; background: #fff; cursor: pointer; text-decoration: none; color: inherit; font-size: 0.9rem; }
table { width: 100%; border-collapse: collapse; font-size: 0.82rem; margin-top: 12px; }
th, td { text-align: left; padding: 6px 8px; border-bottom: 1px solid #f1f2f6; }
code { background: #f1f2f6; padding: 2px 4px; border-radius: 3px; }
.ok { color: #00b894; margin: 8px 0; }
.bad { color: #d63031; margin: 8px 0; }
</style>
