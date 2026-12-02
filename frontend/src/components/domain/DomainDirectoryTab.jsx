import { useCallback, useEffect, useMemo, useState } from 'react'
import { apiRequest } from '../../api/client'
import { useApp } from '../../store/AppContext'
import Icon from '../Icon'
import Modal from '../Modal'
import DomainOuTree from './DomainOuTree'
import {
  adStatusBadgeClass,
  formatShortOu,
  genAdPassword,
  getOuBreadcrumb,
  sortItems,
} from '../../utils/adHelpers'

const EMPTY_USER_FORM = {
  first: '',
  last: '',
  display: '',
  group_id: '',
  description: '',
  office: '',
  phone: '',
  email: '',
  title: '',
  department: '',
  logon: '',
  ou: '',
  password: '',
  must_change: true,
  enabled: true,
}

export default function DomainDirectoryTab({ status, canWrite, isSuperadmin, onOpenSettings }) {
  const { toast, adVersion } = useApp()

  const [ous, setOus] = useState([])
  const [selectedOu, setSelectedOu] = useState('')
  const [includeSub, setIncludeSub] = useState(false)
  const [openDns, setOpenDns] = useState(() => new Set())

  const [users, setUsers] = useState([])
  const [selectedDns, setSelectedDns] = useState(() => new Set())
  const [searchQ, setSearchQ] = useState('')
  const [statusFilter, setStatusFilter] = useState('')
  const [sortState, setSortState] = useState({ key: 'name', dir: 'asc', type: 'str' })

  const [loadingTree, setLoadingTree] = useState(false)
  const [loadingUsers, setLoadingUsers] = useState(false)
  const [error, setError] = useState('')
  const [treeError, setTreeError] = useState('')

  // Add / Edit User modal
  const [userModal, setUserModal] = useState(null) // null | { mode: 'add' | 'edit', dn?, logon? }
  const [userForm, setUserForm] = useState(EMPTY_USER_FORM)
  const [logonTouched, setLogonTouched] = useState(false)
  const [userSaving, setUserSaving] = useState(false)
  const [userModalErr, setUserModalErr] = useState('')

  // Reset Password modal
  const [resetTarget, setResetTarget] = useState(null)
  const [resetForm, setResetForm] = useState({ password: '', must_change: true, unlock: false })
  const [resetSaving, setResetSaving] = useState(false)
  const [resetErr, setResetErr] = useState('')

  // Bulk confirm modal
  const [bulkAction, setBulkAction] = useState(null) // 'unlock' | 'enable' | 'disable' | null
  const [bulkSaving, setBulkSaving] = useState(false)

  const loadUsers = useCallback(async (ouDn, subFlag) => {
    setSelectedDns(new Set())
    if (!ouDn) {
      setUsers([])
      return
    }
    setLoadingUsers(true)
    setError('')
    const res = await apiRequest(`/api/ad/users?ou=${encodeURIComponent(ouDn)}&sub=${Boolean(subFlag)}`)
    setLoadingUsers(false)
    if (!res.ok || !Array.isArray(res.data)) {
      setError(res.error || 'Failed to load AD users.')
      setUsers([])
      return
    }
    setUsers(res.data)
  }, [])

  const reloadAll = useCallback(async () => {
    if (!status?.configured) return
    setLoadingTree(true)
    setTreeError('')
    const res = await apiRequest('/api/ad/ous')
    setLoadingTree(false)
    if (!res.ok || !Array.isArray(res.data)) {
      setTreeError(res.error || 'Failed to load OUs.')
      return
    }
    const nextOus = res.data
    setOus(nextOus)
    setSelectedOu((prev) => {
      if (prev && nextOus.some((o) => o.dn === prev)) return prev
      const root = nextOus.find((o) => o.root)
      if (root) {
        setOpenDns((cur) => {
          const next = new Set(cur)
          next.add(root.dn)
          return next
        })
        return root.dn
      }
      return ''
    })
  }, [status?.configured])

  useEffect(() => {
    if (status?.configured) reloadAll()
  }, [status?.configured, adVersion, reloadAll])

  useEffect(() => {
    if (status?.configured && selectedOu) {
      loadUsers(selectedOu, includeSub)
    }
  }, [status?.configured, selectedOu, includeSub, adVersion, loadUsers])

  const ouTrail = useMemo(() => getOuBreadcrumb(ous, selectedOu), [ous, selectedOu])
  const currentOuName = useMemo(
    () => ous.find((o) => o.dn === selectedOu)?.name || 'Select an OU',
    [ous, selectedOu],
  )

  const visibleUsers = useMemo(() => {
    const q = searchQ.trim().toLowerCase()
    const filtered = users.filter((u) => {
      if (statusFilter && u.status !== statusFilter) return false
      if (!q) return true
      return [u.name, u.logon, u.email, u.group_id, u.description].some((v) =>
        String(v || '').toLowerCase().includes(q),
      )
    })
    return sortItems(filtered, sortState)
  }, [users, searchQ, statusFilter, sortState])

  const selectedUsers = useMemo(
    () => users.filter((u) => selectedDns.has(u.dn)),
    [users, selectedDns],
  )
  const allVisibleSelected =
    visibleUsers.length > 0 && visibleUsers.every((u) => selectedDns.has(u.dn))

  const toggleSort = (key) => {
    setSortState((cur) =>
      cur.key === key
        ? { ...cur, dir: cur.dir === 'asc' ? 'desc' : 'asc' }
        : { key, dir: 'asc', type: 'str' },
    )
  }

  const sortIndicator = (key) => {
    if (sortState.key !== key) return ''
    return sortState.dir === 'asc' ? ' ▲' : ' ▼'
  }

  const toggleOuExpand = (dn) => {
    setOpenDns((cur) => {
      const next = new Set(cur)
      if (next.has(dn)) next.delete(dn)
      else next.add(dn)
      return next
    })
  }

  const toggleSelectUser = (dn) => {
    setSelectedDns((cur) => {
      const next = new Set(cur)
      if (next.has(dn)) next.delete(dn)
      else next.add(dn)
      return next
    })
  }

  const toggleSelectAll = (checked) => {
    setSelectedDns(checked ? new Set(visibleUsers.map((u) => u.dn)) : new Set())
  }

  const computeLogon = (first, last) => {
    const fmt = status?.logon_format || '{first}.{last}'
    const fv = first.trim().toLowerCase()
    const lv = last.trim().toLowerCase()
    return fmt
      .replace('{first}', fv)
      .replace('{last}', lv)
      .replace('{f}', fv[0] || '')
      .replace(/^\.|\.$/g, '')
      .replace(/\.{2,}/g, '.')
      .slice(0, 20)
  }

  const openAddModal = () => {
    const defaultOu = ous.some((o) => o.dn === selectedOu) ? selectedOu : status?.default_ou || ''
    setUserModalErr('')
    setLogonTouched(false)
    setUserForm({
      ...EMPTY_USER_FORM,
      ou: defaultOu,
      password: genAdPassword(Math.max(12, status?.password_min_length ?? 8)),
      must_change: status?.must_change ?? true,
      enabled: status?.enable_new ?? true,
    })
    setUserModal({ mode: 'add' })
  }

  const openEditModal = () => {
    const target = selectedUsers[0]
    if (!target) return
    setUserModalErr('')
    setUserForm({
      ...EMPTY_USER_FORM,
      first: target.first || '',
      last: target.last || '',
      display: target.display || '',
      group_id: target.group_id || '',
      description: target.description || '',
      office: target.office || '',
      phone: target.phone || '',
      email: target.email || '',
      title: target.title || '',
      department: target.department || '',
      logon: target.logon || '',
      ou: target.ou || '',
    })
    setUserModal({ mode: 'edit', dn: target.dn, logon: target.logon })
  }

  const saveUserModal = async (e) => {
    e.preventDefault()
    setUserSaving(true)
    setUserModalErr('')
    let res
    if (userModal.mode === 'add') {
      res = await apiRequest('/api/ad/users', {
        method: 'POST',
        body: userForm,
      })
    } else {
      const { logon: _l, password: _p, must_change: _m, enabled: _e, ...updates } = userForm
      res = await apiRequest('/api/ad/users', {
        method: 'PUT',
        body: { dn: userModal.dn, ...updates },
      })
    }
    setUserSaving(false)
    if (!res.ok) {
      setUserModalErr(res.error || 'Failed to save user.')
      return
    }
    toast(userModal.mode === 'add' ? `AD user "${userForm.logon}" created.` : `AD user "${userModal.logon}" updated.`)
    setUserModal(null)
    await loadUsers(selectedOu, includeSub)
  }

  const openResetModal = () => {
    const target = selectedUsers[0]
    if (!target) return
    setResetErr('')
    setResetForm({
      password: genAdPassword(Math.max(12, status?.password_min_length ?? 8)),
      must_change: status?.must_change ?? true,
      unlock: target.status === 'Locked',
    })
    setResetTarget(target)
  }

  const submitResetPassword = async (e) => {
    e.preventDefault()
    if (!resetTarget) return
    setResetSaving(true)
    setResetErr('')
    const res = await apiRequest('/api/ad/users/reset-password', {
      method: 'POST',
      body: { dn: resetTarget.dn, ...resetForm },
    })
    setResetSaving(false)
    if (!res.ok) {
      setResetErr(res.error || 'Failed to reset password.')
      return
    }
    toast(`Password reset for "${resetTarget.logon}".`)
    setResetTarget(null)
    await loadUsers(selectedOu, includeSub)
  }

  const bulkEligible = useMemo(() => {
    if (bulkAction === 'unlock') return selectedUsers.filter((u) => u.status === 'Locked')
    if (bulkAction === 'enable') return selectedUsers.filter((u) => u.status === 'Disabled')
    if (bulkAction === 'disable') return selectedUsers.filter((u) => u.status !== 'Disabled')
    return []
  }, [bulkAction, selectedUsers])

  const confirmBulkAction = async () => {
    if (!bulkAction || bulkEligible.length === 0) return
    setBulkSaving(true)
    const res = await apiRequest(`/api/ad/users/${bulkAction}`, {
      method: 'POST',
      body: { dns: bulkEligible.map((u) => u.dn) },
    })
    setBulkSaving(false)
    setBulkAction(null)
    if (!res.ok || !Array.isArray(res.data)) {
      toast(res.error || 'Bulk action failed.', 'error')
      return
    }
    const okCount = res.data.filter((x) => x.ok).length
    const failCount = res.data.length - okCount
    if (failCount > 0) {
      const firstErr = res.data.find((x) => !x.ok)?.error || 'Some items failed'
      toast(`${okCount} succeeded, ${failCount} failed: ${firstErr}`, 'error')
    } else {
      toast(`${okCount} account(s) updated (${bulkAction}).`)
    }
    await loadUsers(selectedOu, includeSub)
  }

  const copyPassword = async (pw) => {
    if (!pw) return
    try {
      await navigator.clipboard.writeText(pw)
      toast('Password copied to clipboard.', 'info')
    } catch {
      toast('Clipboard permission unavailable.', 'error')
    }
  }

  if (status && !status.configured) {
    return (
      <div className="notice warn">
        <Icon name="alert" />
        <span>
          Active Directory is not configured yet.{' '}
          {isSuperadmin ? (
            <button type="button" className="link-btn" onClick={onOpenSettings}>
              Open Settings
            </button>
          ) : (
            'Ask a superadmin to configure Domain Management > Settings and AD_BIND_PASSWORD.'
          )}
        </span>
      </div>
    )
  }

  return (
    <>
      {error && (
        <div className="notice err" role="alert">
          <Icon name="alert" />
          <span>{error}</span>
        </div>
      )}

      <div className="ad-wrap">
        <DomainOuTree
          ous={ous}
          selectedOu={selectedOu}
          openDns={openDns}
          loading={loadingTree}
          treeError={treeError}
          onSelect={(dn) => setSelectedOu(dn)}
          onToggle={toggleOuExpand}
          onSetOpenDns={setOpenDns}
        />

        <div className="card ad-main">
          <div className="ad-panel-head">
            <div>
              <h3>{currentOuName}</h3>
              {ouTrail.length > 1 ? (
                <div className="ad-crumbs" aria-label="OU path">
                  {ouTrail.map((node, idx) => (
                    <span key={node.dn} className="ad-crumb-item">
                      {idx > 0 && <span className="ad-crumb-sep">›</span>}
                      {idx < ouTrail.length - 1 ? (
                        <button type="button" className="ad-crumb-btn" onClick={() => setSelectedOu(node.dn)}>
                          {node.name}
                        </button>
                      ) : (
                        <span className="ad-crumb-cur">{node.name}</span>
                      )}
                    </span>
                  ))}
                  <span className="ad-crumb-sep">·</span>
                  <span>
                    {visibleUsers.length} of {users.length} users
                  </span>
                </div>
              ) : (
                <p>
                  {visibleUsers.length} of {users.length} users
                </p>
              )}
            </div>

            <div className="ad-head-controls">
              <label className="ad-check-inline">
                <input
                  type="checkbox"
                  checked={includeSub}
                  onChange={(e) => setIncludeSub(e.target.checked)}
                />
                <span>Include sub-OUs</span>
              </label>
              <button type="button" className="btn btn-sm" onClick={reloadAll} title="Refresh OU tree and users">
                <Icon name="refresh" /> Refresh
              </button>
            </div>
          </div>

          <div className="toolbar">
            <div className="input-icon">
              <Icon name="search" />
              <input
                type="search"
                className="input"
                placeholder="Filter by name, logon, email, group ID..."
                value={searchQ}
                onChange={(e) => setSearchQ(e.target.value)}
                aria-label="Filter AD users"
              />
            </div>
            <select
              className="select"
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
              aria-label="Filter status"
            >
              <option value="">All statuses</option>
              <option value="Active">Active</option>
              <option value="Locked">Locked</option>
              <option value="Disabled">Disabled</option>
              <option value="Password Expired">Password Expired</option>
            </select>
            {(searchQ || statusFilter) && (
              <button
                type="button"
                className="btn btn-sm"
                onClick={() => {
                  setSearchQ('')
                  setStatusFilter('')
                }}
              >
                Clear
              </button>
            )}
            <span className="count">
              Showing {visibleUsers.length} of {users.length}
            </span>
          </div>

          <div className="table-wrap">
            {loadingUsers ? (
              <div className="empty">
                <p>Loading AD users...</p>
              </div>
            ) : visibleUsers.length === 0 ? (
              <div className="empty">
                <Icon name="users" />
                <p>No AD users found in this OU.</p>
              </div>
            ) : (
              <table className="table ad-table">
                <thead>
                  <tr>
                    <th className="ad-col-check">
                      <input
                        type="checkbox"
                        checked={allVisibleSelected}
                        aria-label="Select all users"
                        onChange={(e) => toggleSelectAll(e.target.checked)}
                      />
                    </th>
                    <th className="sortable" onClick={() => toggleSort('name')}>
                      Name{sortIndicator('name')}
                    </th>
                    <th className="sortable" onClick={() => toggleSort('logon')}>
                      Logon Name{sortIndicator('logon')}
                    </th>
                    <th className="sortable" onClick={() => toggleSort('group_id')}>
                      Group ID{sortIndicator('group_id')}
                    </th>
                    <th className="sortable" onClick={() => toggleSort('description')}>
                      Description{sortIndicator('description')}
                    </th>
                    <th className="sortable" onClick={() => toggleSort('office')}>
                      Office{sortIndicator('office')}
                    </th>
                    <th className="sortable" onClick={() => toggleSort('email')}>
                      Email{sortIndicator('email')}
                    </th>
                    <th className="sortable" onClick={() => toggleSort('status')}>
                      Status{sortIndicator('status')}
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {visibleUsers.map((u) => {
                    const selected = selectedDns.has(u.dn)
                    return (
                      <tr
                        key={u.dn}
                        className={selected ? 'ad-row-selected' : ''}
                        onClick={() => {
                          if (!window.getSelection?.()?.toString()) toggleSelectUser(u.dn)
                        }}
                      >
                        <td className="ad-col-check" data-label="Select" onClick={(e) => e.stopPropagation()}>
                          <input
                            type="checkbox"
                            checked={selected}
                            aria-label={`Select ${u.name}`}
                            onChange={() => toggleSelectUser(u.dn)}
                          />
                        </td>
                        <td className="cell-main">
                          <strong>{u.name}</strong>
                          <small className="ad-mobile-sub">{u.logon || '—'}</small>
                        </td>
                        <td data-label="Logon Name">
                          <span className="code-pill">{u.logon || '—'}</span>
                        </td>
                        <td data-label="Group ID">{u.group_id || '—'}</td>
                        <td data-label="Description" title={u.description || undefined}>
                          {u.description || '—'}
                        </td>
                        <td data-label="Office">{u.office || '—'}</td>
                        <td data-label="Email" title={u.email || undefined}>
                          {u.email || '—'}
                        </td>
                        <td data-label="Status">
                          <span className={`badge ${adStatusBadgeClass(u.status)}`}>
                            <span className="dot" />
                            {u.status}
                          </span>
                        </td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            )}
          </div>

          <div className="ad-actions">
            <button
              type="button"
              className="btn btn-primary btn-sm"
              disabled={!canWrite || !selectedOu}
              title={!canWrite ? 'Read-only access: cannot add AD users' : ''}
              onClick={openAddModal}
            >
              <Icon name="plus" /> Add User
            </button>
            <button
              type="button"
              className="btn btn-sm"
              disabled={!canWrite || selectedUsers.length !== 1}
              title={!canWrite ? 'Read-only access: cannot edit AD users' : ''}
              onClick={openEditModal}
            >
              <Icon name="edit" /> Edit
            </button>
            <button
              type="button"
              className="btn btn-sm"
              disabled={!canWrite || !selectedUsers.some((u) => u.status === 'Locked')}
              title={!canWrite ? 'Read-only access: cannot unlock AD users' : ''}
              onClick={() => setBulkAction('unlock')}
            >
              <Icon name="unlock" /> Unlock
            </button>
            <button
              type="button"
              className="btn btn-sm"
              disabled={!canWrite || selectedUsers.length !== 1}
              title={!canWrite ? 'Read-only access: cannot reset passwords' : ''}
              onClick={openResetModal}
            >
              <Icon name="key" /> Reset Password
            </button>
            <button
              type="button"
              className="btn btn-sm"
              disabled={!canWrite || !selectedUsers.some((u) => u.status === 'Disabled')}
              title={!canWrite ? 'Read-only access: cannot enable AD users' : ''}
              onClick={() => setBulkAction('enable')}
            >
              <Icon name="check" /> Enable
            </button>
            <button
              type="button"
              className="btn btn-danger btn-sm"
              disabled={!canWrite || !selectedUsers.some((u) => u.status !== 'Disabled')}
              title={!canWrite ? 'Read-only access: cannot disable AD users' : ''}
              onClick={() => setBulkAction('disable')}
            >
              <Icon name="ban" /> Disable
            </button>
            <span className="ad-sel-count">{selectedUsers.length} selected</span>
          </div>
        </div>
      </div>

      {userModal && (
        <Modal
          wide
          title={userModal.mode === 'add' ? 'Add AD User' : `Edit ${userModal.logon}`}
          subtitle={userModal.mode === 'add' ? 'Create a new Active Directory user inside a Managed OU' : 'Update user attributes or move OU'}
          onClose={() => setUserModal(null)}
          footer={
            <>
              <button type="button" className="btn" onClick={() => setUserModal(null)}>
                Cancel
              </button>
              <button type="submit" form="ad-user-form" className="btn btn-primary" disabled={userSaving}>
                {userSaving ? 'Saving...' : userModal.mode === 'add' ? 'Create User' : 'Save Changes'}
              </button>
            </>
          }
        >
          <form id="ad-user-form" onSubmit={saveUserModal}>
            {userModalErr && <div className="notice err">{userModalErr}</div>}
            <div className="grid-2">
              <div className="field">
                <label>First Name</label>
                <input
                  className="input"
                  value={userForm.first}
                  onChange={(e) => {
                    const first = e.target.value
                    setUserForm((f) => ({
                      ...f,
                      first,
                      logon: userModal.mode === 'add' && !logonTouched ? computeLogon(first, f.last) : f.logon,
                    }))
                  }}
                />
              </div>
              <div className="field">
                <label>Last Name</label>
                <input
                  className="input"
                  value={userForm.last}
                  onChange={(e) => {
                    const last = e.target.value
                    setUserForm((f) => ({
                      ...f,
                      last,
                      logon: userModal.mode === 'add' && !logonTouched ? computeLogon(f.first, last) : f.logon,
                    }))
                  }}
                />
              </div>
              <div className="field">
                <label>Display Name</label>
                <input
                  className="input"
                  placeholder="Auto from first + last name"
                  value={userForm.display}
                  onChange={(e) => setUserForm((f) => ({ ...f, display: e.target.value }))}
                />
              </div>
              <div className="field">
                <label>Group ID</label>
                <input
                  className="input"
                  value={userForm.group_id}
                  onChange={(e) => setUserForm((f) => ({ ...f, group_id: e.target.value }))}
                />
              </div>
              <div className="field">
                <label>Description</label>
                <input
                  className="input"
                  value={userForm.description}
                  onChange={(e) => setUserForm((f) => ({ ...f, description: e.target.value }))}
                />
              </div>
              <div className="field">
                <label>Office</label>
                <input
                  className="input"
                  value={userForm.office}
                  onChange={(e) => setUserForm((f) => ({ ...f, office: e.target.value }))}
                />
              </div>
              <div className="field">
                <label>Phone</label>
                <input
                  className="input"
                  value={userForm.phone}
                  onChange={(e) => setUserForm((f) => ({ ...f, phone: e.target.value }))}
                />
              </div>
              <div className="field">
                <label>Email</label>
                <input
                  type="email"
                  className="input"
                  value={userForm.email}
                  onChange={(e) => setUserForm((f) => ({ ...f, email: e.target.value }))}
                />
              </div>
              <div className="field">
                <label>Job Title</label>
                <input
                  className="input"
                  value={userForm.title}
                  onChange={(e) => setUserForm((f) => ({ ...f, title: e.target.value }))}
                />
              </div>
              <div className="field">
                <label>Department</label>
                <input
                  className="input"
                  value={userForm.department}
                  onChange={(e) => setUserForm((f) => ({ ...f, department: e.target.value }))}
                />
              </div>
              <div className="field">
                <label>Logon Name {userModal.mode === 'add' ? '*' : ''}</label>
                <input
                  className="input"
                  required={userModal.mode === 'add'}
                  maxLength={20}
                  disabled={userModal.mode === 'edit'}
                  placeholder={status?.logon_format}
                  value={userForm.logon}
                  onChange={(e) => {
                    setLogonTouched(true)
                    setUserForm((f) => ({ ...f, logon: e.target.value }))
                  }}
                />
                {userModal.mode === 'add' && (
                  <span className="hint">
                    UPN: logon{status?.upn_suffix || `@${status?.domain || ''}`} · pattern {status?.logon_format}
                  </span>
                )}
              </div>
              <div className="field">
                <label>{userModal.mode === 'add' ? 'Target OU *' : 'Move to OU'}</label>
                <select
                  className="select"
                  required
                  value={userForm.ou}
                  onChange={(e) => setUserForm((f) => ({ ...f, ou: e.target.value }))}
                >
                  {ous.map((o) => (
                    <option key={o.dn} value={o.dn}>
                      {formatShortOu(o.dn)}
                    </option>
                  ))}
                </select>
              </div>
            </div>

            {userModal.mode === 'add' && (
              <>
                <div className="field">
                  <label>Initial Password * (min. {status?.password_min_length ?? 8} chars)</label>
                  <div className="ad-pw-row">
                    <input
                      className="input"
                      required
                      minLength={status?.password_min_length ?? 8}
                      value={userForm.password}
                      onChange={(e) => setUserForm((f) => ({ ...f, password: e.target.value }))}
                    />
                    <button
                      type="button"
                      className="btn btn-sm"
                      onClick={() =>
                        setUserForm((f) => ({
                          ...f,
                          password: genAdPassword(Math.max(12, status?.password_min_length ?? 8)),
                        }))
                      }
                    >
                      Generate
                    </button>
                    <button
                      type="button"
                      className="btn btn-sm"
                      onClick={() => copyPassword(userForm.password)}
                    >
                      <Icon name="copy" /> Copy
                    </button>
                  </div>
                </div>
                <div className="ad-check-stack">
                  <label className="ad-check-inline">
                    <input
                      type="checkbox"
                      checked={userForm.must_change}
                      onChange={(e) => setUserForm((f) => ({ ...f, must_change: e.target.checked }))}
                    />
                    <span>User must change password at next logon</span>
                  </label>
                  <label className="ad-check-inline">
                    <input
                      type="checkbox"
                      checked={userForm.enabled}
                      onChange={(e) => setUserForm((f) => ({ ...f, enabled: e.target.checked }))}
                    />
                    <span>Enable account</span>
                  </label>
                </div>
              </>
            )}
          </form>
        </Modal>
      )}

      {resetTarget && (
        <Modal
          title={`Reset Password: ${resetTarget.logon}`}
          subtitle={resetTarget.name}
          onClose={() => setResetTarget(null)}
          footer={
            <>
              <button type="button" className="btn" onClick={() => setResetTarget(null)}>
                Cancel
              </button>
              <button type="submit" form="ad-reset-form" className="btn btn-primary" disabled={resetSaving}>
                {resetSaving ? 'Resetting...' : 'Reset Password'}
              </button>
            </>
          }
        >
          <form id="ad-reset-form" onSubmit={submitResetPassword}>
            {resetErr && <div className="notice err">{resetErr}</div>}
            <div className="field">
              <label>New Password * (min. {status?.password_min_length ?? 8} chars)</label>
              <div className="ad-pw-row">
                <input
                  className="input"
                  required
                  minLength={status?.password_min_length ?? 8}
                  autoComplete="off"
                  value={resetForm.password}
                  onChange={(e) => setResetForm((f) => ({ ...f, password: e.target.value }))}
                />
                <button
                  type="button"
                  className="btn btn-sm"
                  onClick={() =>
                    setResetForm((f) => ({
                      ...f,
                      password: genAdPassword(Math.max(12, status?.password_min_length ?? 8)),
                    }))
                  }
                >
                  Generate
                </button>
                <button
                  type="button"
                  className="btn btn-sm"
                  onClick={() => copyPassword(resetForm.password)}
                >
                  <Icon name="copy" /> Copy
                </button>
              </div>
            </div>
            <div className="ad-check-stack">
              <label className="ad-check-inline">
                <input
                  type="checkbox"
                  checked={resetForm.must_change}
                  onChange={(e) => setResetForm((f) => ({ ...f, must_change: e.target.checked }))}
                />
                <span>User must change password at next logon</span>
              </label>
              <label className="ad-check-inline">
                <input
                  type="checkbox"
                  checked={resetForm.unlock}
                  onChange={(e) => setResetForm((f) => ({ ...f, unlock: e.target.checked }))}
                />
                <span>Unlock account</span>
              </label>
            </div>
          </form>
        </Modal>
      )}

      {bulkAction && (
        <Modal
          title={`${bulkAction.charAt(0).toUpperCase() + bulkAction.slice(1)} ${bulkEligible.length} user(s)`}
          onClose={() => setBulkAction(null)}
          footer={
            <>
              <button type="button" className="btn" onClick={() => setBulkAction(null)} disabled={bulkSaving}>
                Cancel
              </button>
              <button
                type="button"
                className={`btn ${bulkAction === 'disable' ? 'btn-danger' : 'btn-primary'}`}
                disabled={bulkSaving}
                onClick={confirmBulkAction}
              >
                {bulkSaving ? 'Processing...' : bulkAction.charAt(0).toUpperCase() + bulkAction.slice(1)}
              </button>
            </>
          }
        >
          <p className="card-sub" style={{ marginBottom: 10 }}>
            Apply <strong>{bulkAction}</strong> to the following account(s)?
          </p>
          <ul className="ad-confirm-list">
            {bulkEligible.map((u) => (
              <li key={u.dn}>
                <strong>{u.name}</strong> ({u.logon})
              </li>
            ))}
          </ul>
        </Modal>
      )}
    </>
  )
}
