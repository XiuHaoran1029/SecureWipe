/** 展示层格式化工具（成员 D）。 */

export function formatBytes(n) {
  if (n === null || n === undefined || Number.isNaN(n)) return '—'
  if (n < 1024) return `${n} B`
  const units = ['KB', 'MB', 'GB', 'TB']
  let value = n / 1024
  let i = 0
  while (value >= 1024 && i < units.length - 1) {
    value /= 1024
    i += 1
  }
  return `${value.toFixed(value >= 100 ? 0 : 1)} ${units[i]}`
}

export function formatTime(iso) {
  if (!iso) return '—'
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return iso
  const p = (x) => String(x).padStart(2, '0')
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}:${p(d.getSeconds())}`
}

export function shortHash(h, n = 12) {
  if (!h) return '—'
  if (h.length <= n * 2 + 1) return h
  return `${h.slice(0, n)}…${h.slice(-6)}`
}

export function shortPath(p, n = 58) {
  if (!p) return '—'
  if (p.length <= n) return p
  const head = p.slice(0, Math.floor(n * 0.55))
  const tail = p.slice(-Math.floor(n * 0.3))
  return `${head}…${tail}`
}

/** 去掉扫描根目录前缀，表格里只显示相对路径（避免长前缀把文件名挤掉）。 */
export function relPath(p, root) {
  if (!p) return '—'
  if (!root) return p
  const norm = (x) => String(x).replace(/\\/g, '/').replace(/\/+$/, '')
  const target = norm(p)
  const base = norm(root)
  if (target === base) return p
  if (target.startsWith(base + '/')) return target.slice(base.length + 1)
  return p
}

/** 拆出目录与文件名，表格里两行展示，长路径也能看清是哪个文件。 */
export function splitPath(p) {
  if (!p) return { dir: '', name: '—' }
  const idx = Math.max(p.lastIndexOf('\\'), p.lastIndexOf('/'))
  if (idx < 0) return { dir: '', name: p }
  return { dir: p.slice(0, idx), name: p.slice(idx + 1) }
}

export function percent(x) {
  return `${Math.round((x || 0) * 100)}%`
}

export function duration(ms) {
  if (!ms && ms !== 0) return '—'
  if (ms < 1000) return `${ms} ms`
  return `${(ms / 1000).toFixed(2)} s`
}

export const ALGO_LABEL = {
  single: '单遍随机',
  dod3: '三遍覆写',
  random_n: 'N 遍随机',
}

export const ALGO_DESC = {
  single: '单遍随机字节覆写，速度最快，适合日常清理。',
  dod3: '0x00 → 随机 → 0xFF 三遍覆写，DoD 5220.22-M 风格，合规场景首选。',
  random_n: 'N 遍随机覆写，遍数可配（1–10），安全强度与耗时自行权衡。',
}

export const ACTION_LABEL = {
  scan: '扫描',
  erase: '擦除',
  verify: '校验',
  export: '导出',
  startup: '启动',
}
