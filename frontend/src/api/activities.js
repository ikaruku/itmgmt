// API calls for Daily Activities. Components never build URLs by hand.
import { apiDownload, apiRequest } from './client'

export function normalizeActivity(a) {
  return {
    id: a.id,
    title: a.title,
    description: a.description ?? '',
    date: a.activity_date,
    startTime: a.start_time ? a.start_time.slice(0, 5) : '',
    endTime: a.end_time ? a.end_time.slice(0, 5) : '',
    status: a.status,
    priority: a.priority,
    assignee: a.assignee
      ? { id: a.assignee.id, username: a.assignee.username, fullName: a.assignee.full_name }
      : null,
    project: a.project ? { id: a.project.id, code: a.project.code, name: a.project.name } : null,
    category: a.category ? { id: a.category.id, name: a.category.name, color: a.category.color || 'green' } : null,
    closedAt: a.closed_at,
  }
}

const toBody = (form) => ({
  title: form.title.trim(),
  description: form.description.trim() || null,
  activity_date: form.date,
  start_time: form.startTime || null,
  end_time: form.endTime || null,
  status: form.status,
  priority: form.priority,
  assignee_id: form.assigneeId ? Number(form.assigneeId) : null,
  project_id: form.projectId ? Number(form.projectId) : null,
  category_id: form.categoryId ? Number(form.categoryId) : null,
})

export async function fetchActivities(from, to) {
  const res = await apiRequest(`/api/activities?from=${from}&to=${to}`)
  return res.ok ? { ok: true, items: res.data.map(normalizeActivity) } : res
}

export const createActivity = (form) => apiRequest('/api/activities', { method: 'POST', body: toBody(form) })

export const updateActivity = (id, form) =>
  apiRequest(`/api/activities/${id}`, { method: 'PUT', body: toBody(form) })

export const changeActivityStatus = (id, status) =>
  apiRequest(`/api/activities/${id}/status`, { method: 'PATCH', body: { status } })

export const removeActivity = (id) => apiRequest(`/api/activities/${id}`, { method: 'DELETE' })

export function exportActivitiesExcel({ from, to, status, categoryId, assigneeId, search } = {}) {
  const params = new URLSearchParams()
  if (from) params.set('from', from)
  if (to) params.set('to', to)
  if (status && status !== 'all') params.set('status', status)
  if (categoryId && categoryId !== 'all') params.set('category_id', String(categoryId))
  if (assigneeId) params.set('assignee_id', String(assigneeId))
  if (search && search.trim()) params.set('search', search.trim())
  const qs = params.toString()
  return apiDownload(`/api/activities/export${qs ? `?${qs}` : ''}`, 'daily-activities-report.xlsx')
}

export async function fetchActivityCategories() {
  const res = await apiRequest('/api/activity-categories')
  return res.ok ? { ok: true, items: res.data } : res
}

export const createActivityCategory = (name, color = 'green') =>
  apiRequest('/api/activity-categories', { method: 'POST', body: { name: name.trim(), color } })

export const updateActivityCategory = (id, name, color = 'green') =>
  apiRequest(`/api/activity-categories/${id}`, { method: 'PUT', body: { name: name.trim(), color } })

export const removeActivityCategory = (id) =>
  apiRequest(`/api/activity-categories/${id}`, { method: 'DELETE' })

// Active users that can be assigned (any user who can log in).
export async function fetchAssignableUsers() {
  const res = await apiRequest('/api/assignable-users')
  if (!res.ok) return res
  return { ok: true, users: res.data.map((u) => ({ id: u.id, username: u.username, fullName: u.full_name })) }
}
