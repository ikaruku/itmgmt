import { useEffect, useState } from 'react'
import { fetchAssignableUsers } from '../../api/activities'

// Loads the list of login users that can be assigned. Used by activity and project forms.
export function useAssignableUsers() {
  const [users, setUsers] = useState([])
  useEffect(() => {
    let cancelled = false
    fetchAssignableUsers().then((res) => {
      if (!cancelled && res.ok) setUsers(res.users)
    })
    return () => {
      cancelled = true
    }
  }, [])
  return users
}

// Single-user dropdown. `value` is a user id (or '' for nobody).
export default function UserSelect({ id, users, value, onChange, disabled = false, emptyLabel = 'Unassigned' }) {
  return (
    <select id={id} className="select" value={value} onChange={(e) => onChange(e.target.value)} disabled={disabled}>
      <option value="">{emptyLabel}</option>
      {users.map((u) => (
        <option key={u.id} value={u.id}>
          {u.fullName} (@{u.username})
        </option>
      ))}
    </select>
  )
}
