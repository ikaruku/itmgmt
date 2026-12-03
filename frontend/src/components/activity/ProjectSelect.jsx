import { useCallback, useEffect, useState } from 'react'
import { fetchProjects } from '../../api/projects'
import { useApp } from '../../store/AppContext'

// Loads open projects for the "Project" dropdown in the activity form.
// Users without Read access to Projects simply get an empty list (the API answers 403).
export function useProjectOptions() {
  const { activityVersion, projectVersion } = useApp()
  const [projects, setProjects] = useState([])
  const load = useCallback(async () => {
    const res = await fetchProjects()
    if (res.ok) setProjects(res.items)
  }, [])
  useEffect(() => {
    load()
  }, [load, projectVersion, activityVersion])
  return projects
}

export default function ProjectSelect({ id, projects, value, current, onChange, disabled = false }) {
  // Keep the currently linked project selectable even if it is not in the loaded list.
  const options = current && !projects.some((p) => p.id === current.id) ? [...projects, current] : projects
  return (
    <select id={id} className="select" value={value} onChange={(e) => onChange(e.target.value)} disabled={disabled}>
      <option value="">No project</option>
      {options.map((p) => (
        <option key={p.id} value={p.id}>
          {p.code} - {p.name}
        </option>
      ))}
    </select>
  )
}
