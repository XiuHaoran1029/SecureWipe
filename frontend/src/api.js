/**
 * API 客户端（A 提供骨架，D 按 interfaces.md §5 扩展）
 * 开发时 Vite 代理 /api → http://127.0.0.1:8000
 */

const BASE = '/api'

async function request(method, path, body = null, params = null) {
  let url = BASE + path
  if (params) {
    const qs = new URLSearchParams(params).toString()
    if (qs) url += '?' + qs
  }
  const opts = {
    method,
    headers: { 'Content-Type': 'application/json' },
  }
  if (body) opts.body = JSON.stringify(body)

  const resp = await fetch(url, opts)
  if (!resp.ok) {
    let detail = resp.statusText
    try {
      const data = await resp.json()
      detail = data.detail || detail
    } catch { /* ignore */ }
    throw new Error(detail)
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
