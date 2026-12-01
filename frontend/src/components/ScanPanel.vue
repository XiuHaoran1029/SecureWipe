<template>
  <section class="panel">
    <div class="panel-head">
      <div>
        <h2>① 扫描目标</h2>
        <p>指定目录或文件，先看清将被处理的清单，再进入擦除。路径必须在后端白名单内（samples / data/testdata）。</p>
      </div>
      <button v-if="result" class="btn sm" @click="clear">清空结果</button>
    </div>

    <div class="row" style="margin-top:14px">
      <div class="field grow">
        <label>目标路径</label>
        <input v-model="path" placeholder="例如 samples 或 data/testdata/demo" @keyup.enter="doScan" />
      </div>
      <label class="check auto" style="padding-bottom:9px">
        <input type="checkbox" v-model="recursive" /> 递归子目录
      </label>
      <button class="btn primary auto" :disabled="loading" @click="doScan">
        <span v-if="loading" class="spin"></span>
        {{ loading ? '扫描中…' : '开始扫描' }}
      </button>
    </div>

    <div class="chips" style="margin-top:10px">
      <span class="hint">快捷路径：</span>
      <button v-for="p in quickPaths" :key="p" class="chip" @click="path = p">{{ p }}</button>
    </div>

    <div v-if="error" class="alert bad" style="margin-top:14px">{{ error }}</div>

    <template v-if="result">
      <div class="stats" style="margin-top:18px">
        <div class="stat">
          <div class="k">文件数</div>
          <div class="v">{{ result.files.length }} <small>个</small></div>
        </div>
        <div class="stat">
          <div class="k">总大小</div>
          <div class="v">{{ formatBytes(result.total_size) }}</div>
        </div>
        <div class="stat">
          <div class="k">高风险文件</div>
          <div class="v" :style="{ color: highRiskCount ? 'var(--danger)' : 'inherit' }">
            {{ highRiskCount }} <small>个</small>
          </div>
        </div>
        <div class="stat">
          <div class="k">确认令牌</div>
          <div class="v mono" style="font-size:13px">
            {{ result.confirm_token }}
            <button class="btn ghost sm" @click="copyToken">复制</button>
          </div>
        </div>
      </div>

      <div class="section">
        <div class="flex" style="flex-wrap:wrap">
          <button class="btn sm" @click="selectAll">全选</button>
          <button class="btn sm" @click="clearSelection">清空</button>
          <button class="btn sm" @click="invert">反选</button>
          <label class="check" style="margin-left:6px">
            <input type="checkbox" v-model="onlyHigh" /> 只看高风险
          </label>
          <input v-model="keyword" placeholder="按文件名过滤…" style="max-width:220px;margin-left:auto" />
        </div>

        <div class="table-wrap" style="margin-top:12px">
          <table>
            <thead>
              <tr>
                <th style="width:36px"></th>
                <th style="width:78px">风险</th>
                <th style="width:64px">类型</th>
                <th style="width:96px">大小</th>
                <th>路径</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="f in rows" :key="f.path" :class="{ selected: isSelected(f.path) }">
                <td>
                  <input type="checkbox" :checked="isSelected(f.path)" @change="toggleSelected(f.path)" />
                </td>
                <td>
                  <span class="badge" :class="f.risk_level === 'high' ? 'bad' : 'mute'">
                    {{ f.risk_level === 'high' ? '高敏' : '普通' }}
                  </span>
                </td>
                <td class="muted">{{ extLabel(f.ext) }}</td>
                <td class="muted">{{ formatBytes(f.size_bytes) }}</td>
                <td class="path" :title="f.path">{{ relPath(f.path, result.root) }}</td>
              </tr>
              <tr v-if="!rows.length">
                <td colspan="5" class="empty">没有匹配的文件</td>
              </tr>
            </tbody>
          </table>
        </div>

        <div class="flex" style="margin-top:14px">
          <span class="hint">
            已选 <b>{{ store.selected.length }}</b> / {{ result.files.length }} 个，合计
            <b>{{ formatBytes(selectedSize) }}</b>
          </span>
          <button class="btn primary right" :disabled="!store.selected.length" @click="go('erase')">
            带入擦除（{{ store.selected.length }}）→
          </button>
        </div>
      </div>
    </template>

    <div v-else class="empty" style="margin-top:20px">
      <p>还没有扫描结果。</p>
      <p class="hint">先运行 <code>python main.py init-samples</code> 生成模拟样本，再扫描 <code>samples</code>。</p>
    </div>
  </section>
</template>

<script setup>
import { computed, ref } from 'vue'
import api from '../api.js'
import {
  clearSelection, go, resetFlow, selectedSize, setScan, store, toggleSelected,
} from '../store.js'
import { formatBytes, relPath } from '../utils/format.js'

const path = ref(store.scan?.root || 'samples')
const recursive = ref(true)
const loading = ref(false)
const error = ref('')
const result = ref(store.scan)
const keyword = ref('')
const onlyHigh = ref(false)
const quickPaths = ['samples', 'data/testdata']

const highRiskCount = computed(
  () => (result.value?.files || []).filter((f) => f.risk_level === 'high').length,
)

const rows = computed(() => {
  const files = result.value?.files || []
  const kw = keyword.value.trim().toLowerCase()
  return files.filter((f) => {
    if (onlyHigh.value && f.risk_level !== 'high') return false
    if (kw && !f.path.toLowerCase().includes(kw)) return false
    return true
  })
})

function isSelected(p) {
  return store.selected.includes(p)
}

function selectAll() {
  const next = new Set([...store.selected, ...rows.value.map((f) => f.path)])
  store.selected = [...next]
}

function invert() {
  const visible = rows.value.map((f) => f.path)
  const visibleSet = new Set(visible)
  const kept = store.selected.filter((p) => !visibleSet.has(p))
  const added = visible.filter((p) => !store.selected.includes(p))
  store.selected = [...kept, ...added]
}

function extLabel(ext) {
  return ext ? ext.replace('.', '').toUpperCase() : '—'
}

function clear() {
  resetFlow()
  result.value = null
  error.value = ''
}

async function doScan() {
  if (!path.value.trim()) {
    error.value = '请填写目标路径'
    return
  }
  loading.value = true
  error.value = ''
  try {
    const data = await api.scan(path.value.trim(), recursive.value)
    result.value = data
    setScan(data, { selectAll: true })
  } catch (e) {
    error.value = e.message
    result.value = null
  } finally {
    loading.value = false
  }
}

async function copyToken() {
  try {
    await navigator.clipboard.writeText(result.value.confirm_token)
  } catch { /* 剪贴板不可用时忽略 */ }
}
</script>
