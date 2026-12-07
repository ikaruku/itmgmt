// API calls for Projects and Project Tasks (phases).
import { apiDownload, apiRequest } from './client'

const refUser = (u) => (u ? { id: u.id, username: u.username, fullName: u.full_name } : null)

export function normalizeTask(t) {
  return {
    id: t.id,
    projectId: t.project_id,
    phase: t.phase,
    phaseColor: t.phase_color || 'teal',
    title: t.title,
    description: t.description ?? '',
    startDate: t.start_date,
    dueDate: t.due_date,
    status: t.status,
    assignee: refUser(t.assignee),
    sortOrder: t.sort_order ?? 0,
    closedAt: t.closed_at,
  }
}

export function normalizeProjectFile(f) {
  return {
    id: f.id,
    projectId: f.project_id,
    name: f.original_name,
    contentType: f.content_type,
    sizeBytes: f.size_bytes,
    uploader: refUser(f.uploader),
    createdAt: f.created_at,
  }
}

export function normalizeProject(p) {
  return {
    id: p.id,
    code: p.code,
    name: p.name,
    description: p.description ?? '',
    startDate: p.start_date,
    dueDate: p.due_date,
    status: p.status,
    priority: p.priority,
    owner: refUser(p.owner),
    members: p.members.map(refUser),
    closedAt: p.closed_at,
    tasks: Array.isArray(p.tasks) ? p.tasks.map(normalizeTask) : undefined,
    files: Array.isArray(p.files) ? p.files.map(normalizeProjectFile) : undefined,
  }
}

const toBody = (form) => ({
  name: form.name.trim(),
  description: form.description.trim() || null,
  start_date: form.startDate,
  due_date: form.dueDate,
  status: form.status,
  priority: form.priority,
  owner_id: form.ownerId ? Number(form.ownerId) : null,
})

const toTaskBody = (form) => ({
  phase: form.phase.trim(),
  phase_color: form.phaseColor || 'teal',
  title: form.title.trim(),
  description: form.description.trim() || null,
  start_date: form.startDate,
  due_date: form.dueDate,
  status: form.status,
  assignee_id: form.assigneeId ? Number(form.assigneeId) : null,
  sort_order: Number(form.sortOrder) || 0,
})

// Without a range, returns every project (used by the list view and project dropdowns).
export async function fetchProjects(from, to) {
  const query = from && to ? `?from=${from}&to=${to}` : ''
  const res = await apiRequest(`/api/projects${query}`)
  return res.ok ? { ok: true, items: res.data.map(normalizeProject) } : res
}

export async function fetchProjectDetail(id) {
  const res = await apiRequest(`/api/projects/${id}`)
  return res.ok ? { ok: true, project: normalizeProject(res.data) } : res
}

export const createProject = (form) => apiRequest('/api/projects', { method: 'POST', body: toBody(form) })

export const updateProject = (id, form) => apiRequest(`/api/projects/${id}`, { method: 'PUT', body: toBody(form) })

export const changeProjectStatus = (id, status) =>
  apiRequest(`/api/projects/${id}/status`, { method: 'PATCH', body: { status } })

export const removeProject = (id) => apiRequest(`/api/projects/${id}`, { method: 'DELETE' })

export const createProjectTask = (projectId, form) =>
  apiRequest(`/api/projects/${projectId}/tasks`, { method: 'POST', body: toTaskBody(form) })

export const updateProjectTask = (projectId, taskId, form) =>
  apiRequest(`/api/projects/${projectId}/tasks/${taskId}`, { method: 'PUT', body: toTaskBody(form) })

export const changeProjectTaskStatus = (projectId, taskId, status) =>
  apiRequest(`/api/projects/${projectId}/tasks/${taskId}/status`, { method: 'PATCH', body: { status } })

export const removeProjectTask = (projectId, taskId) =>
  apiRequest(`/api/projects/${projectId}/tasks/${taskId}`, { method: 'DELETE' })

export const reorderProjectTasks = (projectId, taskIds) =>
  apiRequest(`/api/projects/${projectId}/tasks/reorder`, {
    method: 'PUT',
    body: { task_ids: taskIds },
  })

export function exportProjectsExcel({ from, to, status, participantId, search } = {}) {
  const params = new URLSearchParams()
  if (from) params.set('from', from)
  if (to) params.set('to', to)
  if (status && status !== 'all') params.set('status', status)
  if (participantId) params.set('participant_id', String(participantId))
  if (search && search.trim()) params.set('search', search.trim())
  const qs = params.toString()
  return apiDownload(`/api/projects/export${qs ? `?${qs}` : ''}`, 'projects-report.xlsx')
}

export function exportProjectDetailExcel(projectId, code = 'project') {
  return apiDownload(`/api/projects/${projectId}/export`, `${code.toLowerCase()}-tasks-report.xlsx`)
}

export function uploadProjectFiles(projectId, fileList) {
  const form = new FormData()
  for (const file of fileList) form.append('files', file)
  return apiRequest(`/api/projects/${projectId}/files`, { method: 'POST', body: form })
}

export const downloadProjectFile = (projectId, fileId, filename) =>
  apiDownload(`/api/projects/${projectId}/files/${fileId}/download`, filename)

export const removeProjectFile = (projectId, fileId) =>
  apiRequest(`/api/projects/${projectId}/files/${fileId}`, { method: 'DELETE' })
