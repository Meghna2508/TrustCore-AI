export const API_URL = (import.meta.env.VITE_API_URL || 'http://127.0.0.1:8000').replace(/\/$/, '')

function describe(detail) {
  if (Array.isArray(detail)) {
    return detail.map((d) => `${(d.loc || []).slice(1).join('.') || 'request'}: ${d.msg}`).join('; ')
  }
  return typeof detail === 'string' ? detail : 'Request failed'
}

async function request(path, options) {
  let res
  try {
    res = await fetch(API_URL + path, options)
  } catch {
    const hosted = !/localhost|127\.0\.0\.1/.test(API_URL)
    throw new Error(`Cannot reach the API at ${API_URL}. ` + (hosted
      ? 'If it is on a free plan it can take up to a minute to wake up; wait, then press Retry.'
      : 'Is the backend running?'))
  }
  if (!res.ok) {
    let message = `HTTP ${res.status}`
    try { message = describe((await res.json()).detail) } catch { /* keep status text */ }
    const err = new Error(message)
    err.status = res.status
    throw err
  }
  return res.json()
}

const post = (path, body) =>
  request(path, body === undefined ? { method: 'POST' } : {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })

export const api = {
  summary: () => request('/summary'),
  scenarios: () => request('/scenarios'),
  runScenario: (name) => post(`/scenarios/${encodeURIComponent(name)}/run`),
  decisions: (limit = 50) => request(`/decisions?limit=${limit}`),
  decision: (id) => request(`/decisions/${id}`),
  history: (incidentId) => request(`/incidents/${encodeURIComponent(incidentId)}/history`),
  pending: () => request('/escalations?status=PENDING&current_only=true'),
  reviews: (limit = 20) => request(`/reviews?limit=${limit}`),
  review: (id, body) => post(`/escalations/${id}/review`, body),
}
