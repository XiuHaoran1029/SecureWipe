<template>
  <section class="panel">
    <div class="panel-head">
      <div>
        <h2>② 安全擦除</h2>
        <p>多轮覆写 → flush/fsync 落盘 → 删除目录项 → 生成销毁证明与审计记录。擦除不可恢复。</p>
      </div>
      <span v-if="taskState === 'running'" class="badge info">
        <span class="spin"></span> 执行中
      </span>
      <span v-else-if="taskState === 'done'" class="badge ok">已完成</span>
      <span v-else-if="taskState === 'failed'" class="badge bad">已失败</span>
    </div>

    <div v-if="!hasTargets" class="empty" style="margin-top:18px">
      <p>还没有待擦除文件。</p>
      <p class="hint">先到「扫描目标」选择目录与文件，再回来执行擦除。</p>
      <button class="btn primary" style="margin-top:12px" @click="go('scan')">去扫描 →</button>
    </div>

    <template v-else>
      <!-- 目标清单 -->
      <div class="section">
        <h3 class="section-title">待擦除文件</h3>
        <div class="stats">
          <div class="stat">
            <div class="k">文件数</div>
            <div class="v">{{ store.selected.length }} <small>个</small></div>
          </div>
          <div class="stat">
            <div class="k">合计大小</div>
            <div class="v">{{ formatBytes(selectedSize) }}</div>
          </div>
          <div class="stat">
            <div class="k">确认令牌</div>
            <div class="v mono" style="font-size:12.5px">{{ store.scan?.confirm_token || '—' }}</div>
          </div>
          <div class="stat">
            <div class="k">扫描根目录</div>
            <div class="v ellipsis" style="font-size:12.5px" :title="store.scan?.root">
              {{ shortPath(store.scan?.root, 34) }}
            </div>
          </div>
        </div>

        <div class="table-wrap" style="margin-top:12px">
          <table>
            <thead>
              <tr><th style="width:78px">风险</th><th style="width:70px">类型</th>
                <th style="width:96px">大小</th><th>路径</th><th style="width:56px"></th></tr>
            </thead>
            <tbody>
              <tr v-for="f in selectedFiles" :key="f.path">
                <td>
                  <span class="badge" :class="f.risk_level === 'high' ? 'bad' : 'mute'">
                    {{ f.risk_level === 'high' ? '高敏' : '普通' }}
                  </span>
                </td>
                <td class="muted">{{ f.ext ? f.ext.replace('.', '').toUpperCase() : '—' }}</td>
                <td class="muted">{{ formatBytes(f.size_bytes) }}</td>
                <td class="path" :title="f.path">{{ relPath(f.path, store.scan?.root) }}</td>
                <td>
                  <button class="btn ghost sm" :disabled="running" @click="remove(f.path)">移除</button>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>

      <hr class="sep" />

      <!-- 参数 -->
      <div class="section">
        <h3 class="section-title">擦除算法</h3>
        <div class="algo-grid">
          <button
            v-for="a in algos"
            :key="a.id"
            class="algo"
            :class="{ on: algo === a.id }"
            :disabled="running"
            @click="algo = a.id"
          >
            <div class="algo-top">
              <b>{{ a.name }}</b>
              <span class="badge" :class="a.id === 'dod3' ? 'ok' : 'mute'">{{ a.tag }}</span>
            </div>
            <p>{{ a.desc }}</p>
            <small class="muted">{{ a.detail }}</small>
          </button>
        </div>

        <div class="row" style="margin-top:16px">
          <div v-if="algo === 'random_n'" class="field" style="width:190px">
            <label>覆写遍数 N（1–10）</label>
            <div class="flex">
              <button class="btn sm" :disabled="running || rounds <= 1" @click="rounds = Math.max(1, rounds - 1)">−</button>
              <input v-model.number="rounds" type="number" min="1" max="10" :disabled="running" style="text-align:center" />
              <button class="btn sm" :disabled="running || rounds >= 10" @click="rounds = Math.min(10, rounds + 1)">+</button>
            </div>
          </div>
          <div v-else class="field" style="width:190px">
            <label>覆写遍数</label>
            <input :value="algo === 'dod3' ? '3 遍（固定）' : '1 遍（固定）'" disabled />
          </div>
          <div class="field grow" style="max-width:280px">
            <label>操作者标识（写入销毁记录与审计日志）</label>
            <input v-model="operator" :disabled="running" placeholder="例如 operator-D" />
          </div>
        </div>

        <div class="alert warn" style="margin-top:16px">
          <span>⚠</span>
          <div>
            <b>二次确认保护</b>：点击后需在弹窗输入 <code>ERASE</code> 才会执行；
            令牌由扫描结果签发，令牌失效则后端拒绝执行。
          </div>
        </div>

        <button class="btn danger block" style="margin-top:14px;padding:12px" :disabled="running" @click="openConfirm">
          开始安全擦除（{{ store.selected.length }} 个文件 · {{ formatBytes(selectedSize) }}）
        </button>
      </div>

      <!-- 进度与结果 -->
      <div v-if="running || taskState" class="section">
        <h3 class="section-title">执行进度</h3>

        <div class="progress"><i :style="{ width: percent(progress) }"></i></div>
        <div class="prog-meta">
          <span>
            {{ percent(progress) }} · 完成 {{ doneCount }} / {{ store.selected.length }}
            <span v-if="currentFile" class="muted"> · 正在处理 {{ shortPath(currentFile, 42) }}</span>
          </span>
          <span>{{ (elapsedMs / 1000).toFixed(1) }} s</span>
        </div>

        <div v-if="error" class="alert bad" style="margin-top:12px">
          <span>✕</span><div>{{ error }}</div>
        </div>

        <div v-if="taskState === 'done'" class="stats" style="margin-top:14px">
          <div class="stat">
            <div class="k">成功</div>
            <div class="v" style="color:var(--ok)">{{ successCount }}</div>
          </div>
          <div class="stat">
            <div class="k">失败</div>
            <div class="v" :style="{ color: failCount ? 'var(--danger)' : 'var(--muted)' }">{{ failCount }}</div>
          </div>
          <div class="stat">
            <div class="k">总耗时</div>
            <div class="v">{{ duration(elapsedMs) }}</div>
          </div>
          <div class="stat">
            <div class="k">平均吞吐</div>
            <div class="v">{{ throughput }} <small>MB/s</small></div>
          </div>
        </div>

        <div class="table-wrap" style="margin-top:12px">
          <table>
            <thead>
              <tr><th style="width:64px">状态</th><th>文件</th><th style="width:90px">大小</th>
                <th style="width:96px">耗时</th><th style="width:150px">SHA-256（前）</th></tr>
            </thead>
            <tbody>
              <tr v-for="r in results" :key="r.path" :class="{ broken: !r.success }">
                <td>
                  <span class="badge" :class="r.success ? 'ok' : 'bad'">{{ r.success ? '成功' : '失败' }}</span>
                </td>
                <td class="path" :title="r.path">
                  {{ relPath(r.path, store.scan?.root) }}
                  <div v-if="r.error" class="hint" style="color:var(--danger)">{{ r.error }}</div>
                </td>
                <td class="muted">{{ formatBytes(r.size_bytes) }}</td>
                <td class="muted">{{ duration(r.elapsed_ms) }}</td>
                <td class="mono muted">{{ shortHash(r.sha256_before, 10) }}</td>
              </tr>
              <tr v-if="!results.length">
                <td colspan="5" class="empty">等待第一个文件完成…</td>
              </tr>
            </tbody>
          </table>
        </div>

        <div v-if="taskState === 'done'" class="flex" style="margin-top:14px">
          <span class="hint">已生成 {{ records.length }} 条销毁记录（哈希链已衔接）。</span>
          <button class="btn primary right" @click="go('records')">查看销毁证明 →</button>
        </div>
      </div>
    </template>

    <ConfirmDialog
      :open="confirmOpen"
      title="确认执行不可恢复的安全擦除"
      confirm-label="确认擦除"
      require-text="ERASE"
      danger
      :busy="running"
      @cancel="confirmOpen = false"
      @confirm="startErase"
    >
      <dl class="kv">
        <dt>文件数</dt><dd><b>{{ store.selected.length }}</b> 个</dd>
        <dt>合计大小</dt><dd>{{ formatBytes(selectedSize) }}</dd>
        <dt>算法</dt><dd>{{ algoLabel }} · {{ algo }} · {{ effectiveRounds }} 遍覆写</dd>
        <dt>操作者</dt><dd>{{ operator || '（未填写）' }}</dd>
        <dt>令牌</dt><dd class="mono">{{ store.scan?.confirm_token }}</dd>
      </dl>
      <div class="alert bad">
        <span>⚠</span>
        <div>擦除后文件内容被覆写并删除，<b>无法通过任何恢复工具还原</b>。请确认这些文件已备份或无需保留。</div>
      </div>
    </ConfirmDialog>
  </section>
</template>

<script setup>
import { computed, onBeforeUnmount, ref } from 'vue'
import api from '../api.js'
import ConfirmDialog from './ConfirmDialog.vue'
import { go, selectedSize, store } from '../store.js'
import {
  ALGO_LABEL, duration, formatBytes, percent, relPath, shortHash, shortPath,
} from '../utils/format.js'

const algos = [
  { id: 'single', name: '单遍随机', tag: '最快', desc: '单遍随机字节覆写',
    detail: '适合日常清理；随机源 os.urandom / secrets' },
  { id: 'dod3', name: '三遍覆写', tag: '推荐', desc: '0x00 → 随机 → 0xFF',
    detail: 'DoD 5220.22-M 风格，合规场景首选' },
  { id: 'random_n', name: 'N 遍随机', tag: '可调', desc: 'N 遍随机覆写',
    detail: '遍数 1–10 可配，安全强度与耗时自行权衡' },
]

const algo = ref(store.algo || 'dod3')
const rounds = ref(store.rounds || 3)
const operator = ref(store.operator || 'operator-D')

const running = ref(false)
const progress = ref(0)
const currentFile = ref('')
const results = ref([])
const records = ref([])
const taskState = ref('')
const error = ref('')
const elapsedMs = ref(0)
const confirmOpen = ref(false)
const startedAt = ref(0)
const finishedAt = ref(0)

let pollTimer = null
let clockTimer = null

const hasTargets = computed(() => store.selected.length > 0)
const selectedFiles = computed(() => {
  const files = store.scan?.files || []
  const map = new Map(files.map((f) => [f.path, f]))
  return store.selected.map((p) => map.get(p)).filter(Boolean)
})
const effectiveRounds = computed(() => {
  if (algo.value === 'single') return 1
  if (algo.value === 'dod3') return 3
  return Math.min(10, Math.max(1, Number(rounds.value) || 1))
})
const algoLabel = computed(() => ALGO_LABEL[algo.value] || algo.value)
const doneCount = computed(() => results.value.length)
const successCount = computed(() => results.value.filter((r) => r.success).length)
const failCount = computed(() => results.value.length - successCount.value)
const throughput = computed(() => {
  const bytes = results.value.reduce((s, r) => s + (r.size_bytes || 0), 0)
  const sec = elapsedMs.value / 1000
  if (!sec || !bytes) return '—'
  return (bytes / 1024 / 1024 / sec).toFixed(1)
})

function remove(path) {
  const i = store.selected.indexOf(path)
  if (i >= 0) store.selected.splice(i, 1)
}

function openConfirm() {
  error.value = ''
  if (!operator.value.trim()) {
    error.value = '请填写操作者标识'
    return
  }
  if (!store.scan?.confirm_token) {
    error.value = '缺少确认令牌，请重新扫描'
    return
  }
  confirmOpen.value = true
}

function stopTimers() {
  if (pollTimer) clearInterval(pollTimer)
  if (clockTimer) clearInterval(clockTimer)
  pollTimer = null
  clockTimer = null
}

onBeforeUnmount(stopTimers)

async function startErase() {
  confirmOpen.value = false
  running.value = true
  taskState.value = 'running'
  error.value = ''
  progress.value = 0
  results.value = []
  records.value = []
  currentFile.value = ''
  elapsedMs.value = 0
  startedAt.value = performance.now()

  clockTimer = setInterval(() => {
    elapsedMs.value = performance.now() - startedAt.value
  }, 200)

  try {
    const { task_id: taskId } = await api.erase({
      confirm_token: store.scan.confirm_token,
      algo: algo.value,
      rounds: effectiveRounds.value,
      operator: operator.value.trim(),
      paths: [...store.selected],
    })
    store.algo = algo.value
    store.rounds = rounds.value
    store.operator = operator.value

    pollTimer = setInterval(async () => {
      try {
        const st = await api.task(taskId)
        progress.value = st.progress || 0
        results.value = st.results || []
        currentFile.value = st.current_file || ''
        if (st.state === 'done' || st.state === 'failed') {
          stopTimers()
          finishedAt.value = performance.now()
          elapsedMs.value = finishedAt.value - startedAt.value
          taskState.value = st.state
          running.value = false
          records.value = st.records || []
          store.lastTask = st
          if (st.state === 'failed') {
            error.value = '任务执行失败：确认令牌无效或路径不在白名单内，请重新扫描后再试。'
          }
        }
      } catch (e) {
        stopTimers()
        running.value = false
        taskState.value = 'failed'
        error.value = e.message
      }
    }, 400)
  } catch (e) {
    stopTimers()
    running.value = false
    taskState.value = 'failed'
    error.value = e.message
  }
}
</script>

<style scoped>
.algo-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(210px, 1fr)); gap: 12px; }
.algo {
  text-align: left; padding: 14px; border-radius: 10px; border: 1px solid var(--line);
  background: #fbfcfe; cursor: pointer; font: inherit; transition: all .15s; color: var(--ink);
}
.algo:hover:not(:disabled) { border-color: #c3d0e0; }
.algo.on { border-color: var(--brand); background: #f5f9ff; box-shadow: 0 0 0 3px var(--brand-weak); }
.algo:disabled { opacity: .6; cursor: not-allowed; }
.algo-top { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
.algo p { margin: 6px 0 2px; font-size: 12.5px; color: var(--ink-2); }
.algo small { font-size: 11.5px; }
</style>
