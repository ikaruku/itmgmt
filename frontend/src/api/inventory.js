// API calls for Asset Inventory (master data, baseline, assets, IP usage).
import { apiDownload, apiRequest } from './client'

const BASE = '/api/inventory'
const json = (method, body) => ({ method, body })

export async function fetchLookups() {
  const res = await apiRequest(`${BASE}/lookups`)
  return res.ok ? { ok: true, data: res.data } : res
}

/* ---------- Master data ---------- */
export async function fetchMaster(kind) {
  const res = await apiRequest(`${BASE}/master/${kind}`)
  return res.ok ? { ok: true, items: res.data } : res
}
export const createMaster = (kind, body) => apiRequest(`${BASE}/master/${kind}`, json('POST', body))
export const updateMaster = (kind, id, body) => apiRequest(`${BASE}/master/${kind}/${id}`, json('PUT', body))
export const removeMaster = (kind, id) => apiRequest(`${BASE}/master/${kind}/${id}`, { method: 'DELETE' })

export async function fetchVlanPrefix() {
  const res = await apiRequest(`${BASE}/vlan-prefix`)
  return res.ok ? { ok: true, prefixBase: res.data.prefix_base } : res
}
export const saveVlanPrefix = (prefixBase) =>
  apiRequest(`${BASE}/vlan-prefix`, json('PUT', { prefix_base: prefixBase }))

/* ---------- Category dynamic fields ---------- */
export async function fetchCategoryFields(categoryId) {
  const res = await apiRequest(`${BASE}/categories/${categoryId}/fields`)
  return res.ok ? { ok: true, items: res.data } : res
}
export const createCategoryField = (categoryId, body) =>
  apiRequest(`${BASE}/categories/${categoryId}/fields`, json('POST', body))
export const updateCategoryField = (categoryId, fieldId, body) =>
  apiRequest(`${BASE}/categories/${categoryId}/fields/${fieldId}`, json('PUT', body))
export const removeCategoryField = (categoryId, fieldId) =>
  apiRequest(`${BASE}/categories/${categoryId}/fields/${fieldId}`, { method: 'DELETE' })

/* ---------- Baseline ---------- */
export async function fetchMatrix() {
  const res = await apiRequest(`${BASE}/baseline/matrix`)
  return res.ok ? { ok: true, matrix: res.data } : res
}

export async function fetchTransactions({ departmentId, modelId, txType, search } = {}) {
  const params = new URLSearchParams()
  if (departmentId) params.set('department_id', departmentId)
  if (modelId) params.set('model_id', modelId)
  if (txType) params.set('tx_type', txType)
  if (search && search.trim()) params.set('search', search.trim())
  const qs = params.toString()
  const res = await apiRequest(`${BASE}/baseline/transactions${qs ? `?${qs}` : ''}`)
  return res.ok ? { ok: true, items: res.data } : res
}

const toTxBody = (form) => ({
  tx_date: form.txDate || null,
  tx_type: form.txType,
  from_dept_id: form.fromDeptId ? Number(form.fromDeptId) : null,
  to_dept_id: form.toDeptId ? Number(form.toDeptId) : null,
  source_name: form.txType === 'purchase' ? (form.sourceName || '').trim() || null : null,
  model_id: Number(form.modelId),
  qty: Number(form.qty),
  reference: form.reference.trim() || null,
  notes: form.notes.trim() || null,
})

export const createTransaction = (form) => apiRequest(`${BASE}/baseline/transactions`, json('POST', toTxBody(form)))
export const updateTransaction = (id, form) =>
  apiRequest(`${BASE}/baseline/transactions/${id}`, json('PUT', toTxBody(form)))
export const removeTransaction = (id) => apiRequest(`${BASE}/baseline/transactions/${id}`, { method: 'DELETE' })

export const exportBaselineExcel = () => apiDownload(`${BASE}/baseline/export`, 'asset-baseline.xlsx')

export function uploadTransactionFiles(txId, fileList) {
  const form = new FormData()
  for (const file of fileList) form.append('files', file)
  return apiRequest(`${BASE}/baseline/transactions/${txId}/files`, { method: 'POST', body: form })
}
export const downloadTransactionFile = (txId, fileId, filename) =>
  apiDownload(`${BASE}/baseline/transactions/${txId}/files/${fileId}/download`, filename)
export const removeTransactionFile = (txId, fileId) =>
  apiRequest(`${BASE}/baseline/transactions/${txId}/files/${fileId}`, { method: 'DELETE' })

/* ---------- Asset List ---------- */
function assetFilterQuery(filters = {}) {
  const params = new URLSearchParams()
  if (filters.search && filters.search.trim()) params.set('search', filters.search.trim())
  for (const [key, param] of [
    ['departmentId', 'department_id'],
    ['vlanId', 'vlan_id'],
    ['modelId', 'model_id'],
    ['categoryId', 'category_id'],
  ]) {
    if (filters[key] !== undefined && filters[key] !== '') params.set(param, filters[key])
  }
  const qs = params.toString()
  return qs ? `?${qs}` : ''
}

export async function fetchAssets(filters = {}) {
  const res = await apiRequest(`${BASE}/assets${assetFilterQuery(filters)}`)
  return res.ok ? { ok: true, items: res.data } : res
}

export const exportAssetsExcel = (filters = {}) =>
  apiDownload(`${BASE}/assets/export${assetFilterQuery(filters)}`, 'asset-list.xlsx')

const toAssetBody = (form) => ({
  asset_code: form.assetCode.trim() || null,
  area: form.area.trim() || null,
  vlan_id: form.vlanId ? Number(form.vlanId) : null,
  user_name: form.userName.trim() || null,
  ad_user: form.adUser.trim() || null,
  ip_address: form.ipAddress.trim() || null,
  attributes: form.attributes || {},
})

export const updateAsset = (id, form) => apiRequest(`${BASE}/assets/${id}`, json('PUT', toAssetBody(form)))

/* ---------- IP Usage ---------- */
export async function fetchIpOverview() {
  const res = await apiRequest(`${BASE}/ip/overview`)
  return res.ok ? { ok: true, data: res.data } : res
}
export async function fetchIpSubnet(prefix) {
  const res = await apiRequest(`${BASE}/ip/subnet/${prefix}`)
  return res.ok ? { ok: true, rows: res.data } : res
}
export const fetchIpEntry = (id) => apiRequest(`${BASE}/ip/entries/${id}`)
export const createIpEntry = (body) => apiRequest(`${BASE}/ip/entries`, json('POST', body))
export const bulkReserveIpEntries = (body) => apiRequest(`${BASE}/ip/entries/bulk`, json('POST', body))
export const updateIpEntry = (id, body) => apiRequest(`${BASE}/ip/entries/${id}`, json('PUT', body))
export const removeIpEntry = (id) => apiRequest(`${BASE}/ip/entries/${id}`, { method: 'DELETE' })
export const exportIpExcel = (prefix = '') =>
  apiDownload(
    `${BASE}/ip/export${prefix ? `?prefix=${encodeURIComponent(prefix)}` : ''}`,
    prefix ? `ip-usage-${prefix}.xlsx` : 'ip-usage.xlsx',
  )
