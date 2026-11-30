<template>
  <section>
    <h2>扫描目标</h2>
    <p class="hint">输入目录路径，点击扫描。结果将显示文件清单与二次确认令牌。</p>

    <div class="row">
      <input v-model="path" placeholder="例如 samples 或 C:\project\samples" />
      <label><input type="checkbox" v-model="recursive" /> 递归子目录</label>
      <button @click="doScan" :disabled="loading">{{ loading ? '扫描中…' : '扫描' }}</button>
    </div>

    <div v-if="error" class="error">{{ error }}</div>

    <div v-if="result">
      <p>共 {{ result.files.length }} 个文件，确认令牌：<code>{{ result.confirm_token }}</code></p>
      <table>
        <thead><tr><th>风险</th><th>大小</th><th>路径</th></tr></thead>
        <tbody>
          <tr v-for="f in result.files" :key="f.path">
            <td>{{ f.risk_level === 'high' ? '⚠ 高' : '' }}</td>
            <td>{{ f.size_bytes }}</td>
            <td>{{ f.path }}</td>
          </tr>
        </tbody>
      </table>
    </div>
  </section>
</template>

<script setup>
// 成员 D：完善交互（复制 token 到擦除页、大小格式化、分页等）
import { ref } from 'vue'
import api from '../api.js'

const path = ref('samples')
const recursive = ref(true)
const loading = ref(false)
const error = ref('')
const result = ref(null)

async function doScan() {
  loading.value = true
  error.value = ''
  try {
    result.value = await api.scan(path.value, recursive.value)
  } catch (e) {
    error.value = e.message
  } finally {
    loading.value = false
  }
}
</script>

<style scoped>
.row { display: flex; gap: 12px; align-items: center; margin: 12px 0; }
input[type="text"], input:not([type]) { flex: 1; padding: 8px; border: 1px solid #dfe6e9; border-radius: 6px; }
button { padding: 8px 20px; background: #0984e3; color: #fff; border: none; border-radius: 6px; cursor: pointer; }
.error { color: #d63031; margin: 8px 0; }
table { width: 100%; border-collapse: collapse; margin-top: 12px; font-size: 0.85rem; }
th, td { text-align: left; padding: 6px 8px; border-bottom: 1px solid #f1f2f6; }
code { background: #f1f2f6; padding: 2px 6px; border-radius: 4px; }
</style>
