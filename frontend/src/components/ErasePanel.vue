<template>
  <section>
    <h2>安全擦除</h2>
    <p class="hint">粘贴扫描获得的确认令牌，选择算法后执行擦除。此操作不可恢复。</p>

    <div class="form">
      <label>确认令牌 <input v-model="token" placeholder="来自扫描结果" /></label>
      <label>算法
        <select v-model="algo">
          <option value="single">single — 单遍随机覆写</option>
          <option value="dod3">dod3 — 三遍覆写（0x00→随机→0xFF）</option>
          <option value="random_n">random_n — N 遍随机覆写</option>
        </select>
      </label>
      <label>遍数 <input type="number" v-model.number="rounds" min="1" max="10" /></label>
      <label>操作者 <input v-model="operator" /></label>
      <label>文件路径（每行一个）
        <textarea v-model="pathsText" rows="4" placeholder="samples/demo.txt"></textarea>
      </label>
      <button @click="doErase" :disabled="running" class="danger">
        {{ running ? `擦除中… ${Math.round(progress * 100)}%` : '执行擦除' }}
      </button>
    </div>

    <div v-if="error" class="error">{{ error }}</div>
    <ul v-if="results.length">
      <li v-for="r in results" :key="r.path">
        {{ r.success ? '✓' : '✗' }} {{ r.path }} <small v-if="r.error">— {{ r.error }}</small>
      </li>
    </ul>
  </section>
</template>

<script setup>
// 成员 D：完善进度条、结果表格、耗时统计展示
import { ref } from 'vue'
import api from '../api.js'

const token = ref('')
const algo = ref('dod3')
const rounds = ref(3)
const operator = ref('operator-A')
const pathsText = ref('')
const running = ref(false)
const progress = ref(0)
const error = ref('')
const results = ref([])

async function doErase() {
  const paths = pathsText.value.split('\n').map(s => s.trim()).filter(Boolean)
  if (!paths.length) { error.value = '请填写至少一个文件路径'; return }
  running.value = true
  error.value = ''
  results.value = []
  try {
    const { task_id } = await api.erase({
      confirm_token: token.value,
      algo: algo.value,
      rounds: rounds.value,
      operator: operator.value,
      paths,
    })
    // 轮询任务状态
    const timer = setInterval(async () => {
      try {
        const st = await api.task(task_id)
        progress.value = st.progress
        results.value = st.results
        if (st.state === 'done' || st.state === 'failed') {
          clearInterval(timer)
          running.value = false
        }
      } catch (e) {
        clearInterval(timer)
        error.value = e.message
        running.value = false
      }
    }, 500)
  } catch (e) {
    error.value = e.message
    running.value = false
  }
}
</script>

<style scoped>
.form { display: flex; flex-direction: column; gap: 10px; margin: 12px 0; max-width: 560px; }
label { display: flex; flex-direction: column; gap: 4px; font-size: 0.9rem; }
input, select, textarea { padding: 8px; border: 1px solid #dfe6e9; border-radius: 6px; font: inherit; }
button { padding: 10px; background: #d63031; color: #fff; border: none; border-radius: 6px; cursor: pointer; }
button:disabled { opacity: 0.6; }
.error { color: #d63031; }
ul { margin: 12px 0; padding-left: 20px; }
</style>
