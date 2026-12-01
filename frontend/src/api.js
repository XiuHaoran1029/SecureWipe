/**
 * API 客户端（A 提供骨架，D 按 interfaces.md §5 补齐）
 * 开发时 Vite 代理 /api → http://127.0.0.1:8000
 */

const BASE = '/api'

async function request(method, path, body = null, params = null) {
  let url = BASE + path
  if (params) {
    const qs = new URLSearchParams(
      Object.entries(params).filter(([, v]) => v !== '' && v !== null && v !== undefined),
    ).toString()
    if (qs) url += '?' + qs
  }
  const opts = { method, headers: { 'Content-Type': 'application/json' } }
  if (body) opts.body = JSON.stringify(body)

  let resp
  try {
    resp = await fetch(url, opts)
  } catch (e) {
    throw new Error('无法连接后端服务，请确认已运行 python main.py serve')
  }

  if (!resp.ok) {
    let detail = `请求失败（HTTP ${resp.status}）`
    try {
      const data = await resp.json()
      if (typeof data.detail === 'string') detail = data.detail
      else if (Array.isArray(data.detail)) {
        detail = data.detail.map((d) => d.msg || JSON.stringify(d)).join('；')
      }
    } catch { /* 保持默认提示 */ }
    const err = new Error(detail)
    err.status = resp.status
    throw err
  }
  const ct = resp.headers.get('content-type') || ''
  return ct.includes('application/json') ? resp.json() : resp.blob()
}

export default {
  health: () => request('GET', '/health'),
  algorithms: () => request('GET', '/algorithms'),
  scan: (path, recursive = true) => request('POST', '/scan', { path, recursive }),
  erase: (payload) => request('POST', '/erase', payload),
  task: (taskId) => request('GET', `/tasks/${taskId}`),
  records: () => request('GET', '/records'),
  verify: (payload) => request('POST', '/records/verify', payload),
  audit: (params = {}) => request('GET', '/audit', null, params),
}

/** 导出下载地址（直接给 <a download> 用，走 Vite 代理）。 */
export const exportUrl = {
  records: (format) => `${BASE}/records/export?format=${format}`,
  audit: (format) => `${BASE}/audit/export?format=${format}`,
}
