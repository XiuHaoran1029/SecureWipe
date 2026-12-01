<template>
  <section class="panel">
    <div class="panel-head">
      <div>
        <h2>③ 销毁证明</h2>
        <p>每条记录携带擦除前 SHA-256、时间戳、操作者与前序哈希，逐条串成哈希链；改动任一字段都会断链。</p>
      </div>
      <div class="flex">
        <button class="btn sm" :disabled="loading" @click="load">
          <span v-if="loading" class="spin"></span> 刷新
        </button>
        <button class="btn sm primary" :disabled="verifying || !records.length" @click="verify">
          {{ verifying ? '校验中…' : '校验哈希链' }}
        </button>
      </div>
    </div>

    <div v-if="error" class="alert bad" style="margin-top:12px">{{ error }}</div>

    <div class="stats" style="margin-top:16px">
      <div class="stat">
        <div class="k">记录总数</div>
        <div class="v">{{ records.length }} <small>条</small></div>
      </div>
      <div class="stat">
        <div class="k">成功擦除</div>
        <div class="v" style="color:var(--ok)">{{ successCount }}</div>
      </div>
      <div class="stat">
        <div class="k">失败记录</div>
        <div class="v" :style="{ color: failCount ? 'var(--danger)' : 'var(--muted)' }">{{ failCount }}</div>
      </div>
      <div class="stat">
        <div class="k">累计销毁数据</div>
        <div class="v">{{ formatBytes(totalBytes) }}</div>
      </div>
    </div>

    <div v-if="verifyResult" class="alert" :class="verifyResult.valid ? 'ok' : 'bad'" style="margin-top:14px">
      <span>{{ verifyResult.valid ? '✓' : '✗' }}</span>
      <div>
        <b>{{ verifyResult.valid ? '哈希链完整，记录未被篡改' : '校验失败：检测到篡改或断链' }}</b>
        <div class="hint" style="color:inherit;opacity:.85">
          共 {{ verifyResult.total }} 条
          <template v-if="verifyResult.broken_at !== null && verifyResult.broken_at !== undefined">
            · 首个异常位置：第 {{ verifyResult.broken_at + 1 }} 条（下标 {{ verifyResult.broken_at }}）
          </template>
          · {{ verifyResult.detail }}
        </div>
      </div>
      <button class="btn ghost sm right" @click="verifyResult = null">收起</button>
    </div>

    <div class="section">
      <div class="flex" style="flex-wrap:wrap">
        <div class="chips">
          <button
            v-for="opt in filters"
            :key="opt.id"
            class="chip"
            :style="filter === opt.id ? 'border-color:var(--brand);color:var(--brand)' : ''"
            @click="filter = opt.id"
          >{{ opt.label }}</button>
        </div>
        <input v-model="keyword" placeholder="按路径/哈希过滤…" style="max-width:240px;margin-left:auto" />
        <a class="btn sm" :href="exportUrl.records('json')" download>导出 JSON</a>
        <a class="btn sm" :href="exportUrl.records('csv')" download>导出 CSV</a>
      </div>

      <div class="table-wrap" style="margin-top:12px">
        <table>
          <thead>
            <tr>
              <th style="width:44px">#</th>
              <th style="width:150px">时间</th>
              <th>文件</th>
              <th style="width:88px">算法</th>
              <th style="width:84px">大小</th>
              <th style="width:78px">耗时</th>
              <th style="width:150px">记录哈希</th>
              <th style="width:64px">状态</th>
            </tr>
          </thead>
          <tbody>
            <template v-for="(r, i) in pageRows" :key="i">
              <tr
                :class="{ selected: expanded === globalIndex(i), broken: !r.file.success }"
                style="cursor:pointer"
                @click="toggleDetail(globalIndex(i))"
              >
                <td class="muted">{{ globalIndex(i) + 1 }}</td>
                <td class="muted nowrap">{{ formatTime(r.timestamp) }}</td>
                <td class="path" :title="r.file.path">
                  <div class="fname">{{ splitPath(r.file.path).name }}</div>
                  <div class="fdir ellipsis">{{ splitPath(r.file.path).dir }}</div>
                </td>
                <td><span class="badge info">{{ ALGO_LABEL[r.file.algo] || r.file.algo }} ×{{ r.file.rounds }}</span></td>
                <td class="muted">{{ formatBytes(r.file.size_bytes) }}</td>
                <td class="muted">{{ duration(r.file.elapsed_ms) }}</td>
                <td class="mono muted">{{ shortHash(r.record_hash, 8) }}</td>
                <td>
                  <span class="badge" :class="r.file.success ? 'ok' : 'bad'">
                    {{ r.file.success ? '有效' : '失败' }}
                  </span>
                </td>
              </tr>
              <tr v-if="expanded === globalIndex(i)" class="detail-cell">
                <td colspan="8">
                  <dl class="detail-grid">
                    <dt>完整路径</dt><dd>{{ r.file.path }}</dd>
                    <dt>擦除前 SHA-256</dt><dd>{{ r.file.sha256_before || '—' }}</dd>
                    <dt>算法 / 遍数</dt><dd>{{ r.file.algo }} / {{ r.file.rounds }}</dd>
                    <dt>耗时 / 大小</dt><dd>{{ r.file.elapsed_ms }} ms / {{ r.file.size_bytes }} 字节</dd>
                    <dt>时间戳</dt><dd>{{ r.timestamp }}</dd>
                    <dt>操作者</dt><dd>{{ r.operator }}</dd>
                    <dt>前序哈希</dt><dd>{{ r.prev_hash }}</dd>
                    <dt>记录哈希</dt><dd>{{ r.record_hash }}</dd>
                    <dt>签名</dt><dd>{{ r.signature || '（未启用本机密钥签名）' }}</dd>
                    <dt v-if="r.file.error">错误</dt><dd v-if="r.file.error" style="color:var(--danger)">{{ r.file.error }}</dd>
                  </dl>
                </td>
              </tr>
            </template>
            <tr v-if="!pageRows.length">
              <td colspan="8" class="empty">
                {{ records.length ? '没有匹配的记录' : '暂无销毁记录，先执行一次擦除。' }}
              </td>
            </tr>
          </tbody>
        </table>
      </div>

      <div class="flex" style="margin-top:12px">
        <span class="hint">
          共 {{ filtered.length }} 条<template v-if="filtered.length">，第 {{ page }} / {{ totalPages }} 页</template>
        </span>
        <div class="right flex">
          <button class="btn sm" :disabled="page <= 1" @click="page--">上一页</button>
          <button class="btn sm" :disabled="page >= totalPages" @click="page++">下一页</button>
        </div>
      </div>
    </div>
  </section>
</template>

<script setup>
import { computed, onActivated, onMounted, ref } from 'vue'
import api, { exportUrl } from '../api.js'
import {
  ALGO_LABEL, duration, formatBytes, formatTime, shortHash, splitPath,
} from '../utils/format.js'

const PAGE_SIZE = 20

const records = ref([])
const loading = ref(false)
const verifying = ref(false)
const error = ref('')
const verifyResult = ref(null)
const filter = ref('all')
const keyword = ref('')
const page = ref(1)
const expanded = ref(-1)

const filters = [
  { id: 'all', label: '全部' },
  { id: 'ok', label: '成功' },
  { id: 'fail', label: '失败' },
]

const successCount = computed(() => records.value.filter((r) => r.file.success).length)
const failCount = computed(() => records.value.length - successCount.value)
const totalBytes = computed(() => records.value.reduce((s, r) => s + (r.file.size_bytes || 0), 0))

const filtered = computed(() => {
  const kw = keyword.value.trim().toLowerCase()
  return records.value.filter((r) => {
    if (filter.value === 'ok' && !r.file.success) return false
    if (filter.value === 'fail' && r.file.success) return false
    if (kw) {
      const hay = `${r.file.path} ${r.record_hash} ${r.prev_hash}`.toLowerCase()
      if (!hay.includes(kw)) return false
    }
    return true
  })
})

const totalPages = computed(() => Math.max(1, Math.ceil(filtered.value.length / PAGE_SIZE)))
const pageRows = computed(() => {
  const start = (page.value - 1) * PAGE_SIZE
  return filtered.value.slice(start, start + PAGE_SIZE)
})

function globalIndex(i) {
  return (page.value - 1) * PAGE_SIZE + i
}

function toggleDetail(idx) {
  expanded.value = expanded.value === idx ? -1 : idx
}

async function load() {
  loading.value = true
  error.value = ''
  try {
    records.value = await api.records()
    if (page.value > totalPages.value) page.value = totalPages.value
  } catch (e) {
    error.value = e.message
    records.value = []
  } finally {
    loading.value = false
  }
}

async function verify() {
  verifying.value = true
  error.value = ''
  try {
    verifyResult.value = await api.verify({ records: records.value })
    if (!verifyResult.value.valid && verifyResult.value.broken_at !== null) {
      const target = verifyResult.value.broken_at
      page.value = Math.floor(target / PAGE_SIZE) + 1
      expanded.value = target
    }
  } catch (e) {
    error.value = e.message
  } finally {
    verifying.value = false
  }
}

onMounted(load)
onActivated(load)
</script>
