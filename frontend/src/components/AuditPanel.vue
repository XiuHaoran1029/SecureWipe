<template>
  <section class="panel">
    <div class="panel-head">
      <div>
        <h2>④ 审计日志</h2>
        <p>扫描、擦除、校验、导出全部留痕（JSONL 追加写）。被白名单拒绝的操作也会记录 result=denied。</p>
      </div>
      <div class="flex">
        <label class="check">
          <input type="checkbox" v-model="autoRefresh" /> 自动刷新
        </label>
        <button class="btn sm" :disabled="loading" @click="load">
          <span v-if="loading" class="spin"></span> 刷新
        </button>
      </div>
    </div>

    <div v-if="error" class="alert bad" style="margin-top:12px">{{ error }}</div>

    <div class="stats" style="margin-top:16px">
      <div class="stat">
        <div class="k">事件总数</div>
        <div class="v">{{ events.length }} <small>条</small></div>
      </div>
      <div class="stat">
        <div class="k">擦除操作</div>
        <div class="v">{{ countBy('action', 'erase') }}</div>
      </div>
      <div class="stat">
        <div class="k">被拒绝</div>
        <div class="v" :style="{ color: countBy('result', 'denied') ? 'var(--danger)' : 'inherit' }">
          {{ countBy('result', 'denied') }}
        </div>
      </div>
      <div class="stat">
        <div class="k">失败</div>
        <div class="v">{{ countBy('result', 'failure') }}</div>
      </div>
    </div>

    <div class="section">
      <div class="row" style="align-items:flex-end">
        <div class="field" style="width:150px">
          <label>操作类型</label>
          <select v-model="action" @change="reload">
            <option value="">全部</option>
            <option v-for="(label, key) in ACTION_LABEL" :key="key" :value="key">{{ label }}（{{ key }}）</option>
          </select>
        </div>
        <div class="field" style="width:180px">
          <label>操作者</label>
          <input v-model="operator" placeholder="全部" @keyup.enter="reload" />
        </div>
        <div class="field" style="width:120px">
          <label>返回条数</label>
          <select v-model.number="limit" @change="reload">
            <option :value="50">50</option>
            <option :value="100">100</option>
            <option :value="200">200</option>
            <option :value="500">500</option>
          </select>
        </div>
        <button class="btn primary" @click="reload">查询</button>
        <div class="right flex">
          <a class="btn sm" :href="exportUrl.audit('jsonl')" download>导出 JSONL</a>
          <a class="btn sm" :href="exportUrl.audit('csv')" download>导出 CSV</a>
        </div>
      </div>

      <div class="table-wrap" style="margin-top:14px">
        <table>
          <thead>
            <tr>
              <th style="width:150px">时间</th>
              <th style="width:76px">类型</th>
              <th style="width:76px">结果</th>
              <th style="width:26%">目标</th>
              <th>详情</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="(e, i) in pageRows" :key="i">
              <td class="muted nowrap">{{ formatTime(e.timestamp) }}</td>
              <td><span class="badge mute">{{ ACTION_LABEL[e.action] || e.action }}</span></td>
              <td>
                <span class="badge" :class="resultClass(e.result)">{{ resultText(e.result) }}</span>
              </td>
              <td class="path" :title="e.target">
                <div class="fname">{{ splitPath(e.target).name }}</div>
                <div class="fdir ellipsis">{{ shortPath(splitPath(e.target).dir, 40) }}</div>
              </td>
              <td class="muted">{{ e.detail || '—' }}</td>
            </tr>
            <tr v-if="!pageRows.length">
              <td colspan="5" class="empty">{{ loaded ? '没有符合条件的审计事件' : '加载中…' }}</td>
            </tr>
          </tbody>
        </table>
      </div>

      <div class="flex" style="margin-top:12px">
        <span class="hint">共 {{ events.length }} 条，第 {{ page }} / {{ totalPages }} 页</span>
        <div class="right flex">
          <button class="btn sm" :disabled="page <= 1" @click="page--">上一页</button>
          <button class="btn sm" :disabled="page >= totalPages" @click="page++">下一页</button>
        </div>
      </div>
    </div>
  </section>
</template>

<script setup>
import { computed, onActivated, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import api, { exportUrl } from '../api.js'
import { ACTION_LABEL, formatTime, shortPath, splitPath } from '../utils/format.js'

const PAGE_SIZE = 20

const action = ref('')
const operator = ref('')
const limit = ref(200)
const events = ref([])
const loading = ref(false)
const loaded = ref(false)
const error = ref('')
const page = ref(1)
const autoRefresh = ref(false)

let timer = null

const totalPages = computed(() => Math.max(1, Math.ceil(events.value.length / PAGE_SIZE)))
const pageRows = computed(() => {
  const start = (page.value - 1) * PAGE_SIZE
  return events.value.slice(start, start + PAGE_SIZE)
})

function countBy(field, value) {
  return events.value.filter((e) => e[field] === value).length
}

function resultClass(r) {
  if (r === 'success') return 'ok'
  if (r === 'denied') return 'warn'
  return 'bad'
}

function resultText(r) {
  return { success: '成功', failure: '失败', denied: '拒绝' }[r] || r
}

async function load() {
  loading.value = true
  error.value = ''
  try {
    const params = { limit: limit.value }
    if (action.value) params.action = action.value
    if (operator.value.trim()) params.operator = operator.value.trim()
    events.value = await api.audit(params)
    loaded.value = true
    if (page.value > totalPages.value) page.value = totalPages.value
  } catch (e) {
    error.value = e.message
  } finally {
    loading.value = false
  }
}

function reload() {
  page.value = 1
  load()
}

function startTimer() {
  stopTimer()
  timer = setInterval(load, 3000)
}

function stopTimer() {
  if (timer) clearInterval(timer)
  timer = null
}

watch(autoRefresh, (on) => (on ? startTimer() : stopTimer()))

onMounted(load)
onActivated(load)
onBeforeUnmount(stopTimer)
</script>
