/**
 * 前端共享状态（成员 D）
 *
 * 四个面板必须串成一条流程：扫描结果 → 选中文件 + 确认令牌 → 擦除 →
 * 销毁记录 → 审计日志。用一个 reactive 单例存放跨面板数据，避免层层传参。
 */
import { computed, reactive } from 'vue'

export const TABS = [
  { id: 'scan', label: '扫描目标', hint: '选择目录、查看文件清单' },
  { id: 'erase', label: '安全擦除', hint: '选算法、二次确认、看进度' },
  { id: 'records', label: '销毁证明', hint: '哈希链校验与导出' },
  { id: 'audit', label: '审计日志', hint: '操作留痕与查询' },
]

export const store = reactive({
  activeTab: 'scan',
  scan: null,            // ScanResult
  selected: [],          // string[] 待擦除路径
  algo: 'dod3',
  rounds: 3,
  operator: 'operator-D',
  lastTask: null,        // 最近一次擦除任务状态
})

export const selectedCount = computed(() => store.selected.length)

export const selectedSize = computed(() => {
  if (!store.scan) return 0
  const map = new Map(store.scan.files.map((f) => [f.path, f.size_bytes]))
  return store.selected.reduce((sum, p) => sum + (map.get(p) || 0), 0)
})

export function go(tab) {
  store.activeTab = tab
}

export function setScan(result, { selectAll = true } = {}) {
  store.scan = result
  store.selected = selectAll ? result.files.map((f) => f.path) : []
}

export function toggleSelected(path) {
  const i = store.selected.indexOf(path)
  if (i >= 0) store.selected.splice(i, 1)
  else store.selected.push(path)
}

export function setSelection(paths) {
  store.selected = [...paths]
}

export function clearSelection() {
  store.selected = []
}

export function resetFlow() {
  store.scan = null
  store.selected = []
  store.lastTask = null
}

/** 步骤状态：done 表示该步已有可用数据，便于顶部导航显示进度。 */
export function stepState(id) {
  if (id === 'scan') return store.scan ? 'done' : ''
  if (id === 'erase') return store.lastTask && store.lastTask.state === 'done' ? 'done' : ''
  if (id === 'records') return store.lastTask && store.lastTask.records?.length ? 'done' : ''
  return ''
}
