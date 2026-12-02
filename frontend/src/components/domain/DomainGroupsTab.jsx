import { useCallback, useEffect, useMemo, useState } from 'react'
import { apiRequest } from '../../api/client'
import { useApp } from '../../store/AppContext'
import Icon from '../Icon'
import Modal from '../Modal'
import DomainOuTree from './DomainOuTree'
import { formatShortOu, getOuBreadcrumb, normDn, sortItems } from '../../utils/adHelpers'

const EMPTY_GROUP_FORM = {
  name: '',
  sam: '',
  scope: 'Global',
  group_type: 'Security',
  description: '',
  email: '',
  ou: '',
}

function principalTitle(p) {
  return p.name || p.logon || p.cn || p.dn
}

function principalSub(p) {
  const parts = []
  if (p.kind === 'group') parts.push('Group')
  else if (p.kind === 'computer') parts.push('Computer')
  if (p.logon) parts.push(p.logon)
  if (p.email) parts.push(p.email)
  return parts.join(' · ')
}

export default function DomainGroupsTab({ status, canWrite, isSuperadmin, onOpenSettings }) {
  const { toast, adVersion } = useApp()

  const [ous, setOus] = useState([])
  const [selectedOu, setSelectedOu] = useState('')
  const [includeSub, setIncludeSub] = useState(false)
  const [openDns, setOpenDns] = useState(() => new Set())

  const [groups, setGroups] = useState([])
  const [selectedDns, setSelectedDns] = useState(() => new Set())
  const [searchQ, setSearchQ] = useState('')
  const [typeFilter, setTypeFilter] = useState('')
  const [scopeFilter, setScopeFilter] = useState('')
  const [sortState, setSortState] = useState({ key: 'name', dir: 'asc', type: 'str' })

  const [loadingTree, setLoadingTree] = useState(false)
  const [loadingGroups, setLoadingGroups] = useState(false)
  const [error, setError] = useState('')
  const [treeError, setTreeError] = useState('')

  // Add / Edit Group modal
  const [groupModal, setGroupModal] = useState(null) // null | { mode: 'add' | 'edit', dn?, name? }
  const [groupForm, setGroupForm] = useState(EMPTY_GROUP_FORM)
  const [samTouched, setSamTouched] = useState(false)
  const [groupSaving, setGroupSaving] = useState(false)
  const [groupErr, setGroupErr] = useState('')

  // Manage Members modal
  const [membersOpen, setMembersOpen] = useState(false)
  const [membersLoading, setMembersLoading] = useState(false)
  const [membersSaving, setMembersSaving] = useState(false)
  const [membersErr, setMembersErr] = useState('')
  const [detailGroup, setDetailGroup] = useState(null)
  const [origMembers, setOrigMembers] = useState(() => new Map())
  const [addedMembers, setAddedMembers] = useState(() => new Map())
  const [removedKeys, setRemovedKeys] = useState(() => new Set())
  const [memberFilterQ, setMemberFilterQ] = useState('')
  const [candQuery, setCandQuery] = useState('')
  const [candKind, setCandKind] = useState('user')
  const [sameOuOnly, setSameOuOnly] = useState(true)
  const [candLoading, setCandLoading] = useState(false)
  const [candidates, setCandidates] = useState([])

  const loadGroups = useCallback(async (ouDn, subFlag) => {
    setSelectedDns(new Set())
    if (!ouDn) {
      setGroups([])
      return
    }
    setLoadingGroups(true)
    setError('')
    const res = await apiRequest(`/api/ad/groups?ou=${encodeURIComponent(ouDn)}&sub=${Boolean(subFlag)}`)
    setLoadingGroups(false)
    if (!res.ok || !Array.isArray(res.data)) {
      setError(res.error || 'Failed to load AD groups.')
      setGroups([])
      return
    }
    setGroups(res.data)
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
      loadGroups(selectedOu, includeSub)
    }
  }, [status?.configured, selectedOu, includeSub, adVersion, loadGroups])

  const ouTrail = useMemo(() => getOuBreadcrumb(ous, selectedOu), [ous, selectedOu])
  const currentOuName = useMemo(
    () => ous.find((o) => o.dn === selectedOu)?.name || 'Select an OU',
    [ous, selectedOu],
  )

  const visibleGroups = useMemo(() => {
    const q = searchQ.trim().toLowerCase()
    const filtered = groups.filter((g) => {
      if (typeFilter && g.group_type !== typeFilter) return false
      if (scopeFilter && g.scope !== scopeFilter) return false
      if (!q) return true
      return [g.name, g.sam, g.description, g.email].some((v) =>
        String(v || '').toLowerCase().includes(q),
      )
    })
    return sortItems(filtered, sortState)
  }, [groups, searchQ, typeFilter, scopeFilter, sortState])

  const selectedGroups = useMemo(
    () => groups.filter((g) => selectedDns.has(g.dn)),
    [groups, selectedDns],
  )
  const allVisibleSelected =
    visibleGroups.length > 0 && visibleGroups.every((g) => selectedDns.has(g.dn))

  const toggleSort = (key, type = 'str') => {
    setSortState((cur) =>
      cur.key === key ? { ...cur, dir: cur.dir === 'asc' ? 'desc' : 'asc' } : { key, dir: 'asc', type },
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

  const toggleSelectGroup = (dn) => {
    setSelectedDns((cur) => {
      const next = new Set(cur)
      if (next.has(dn)) next.delete(dn)
      else next.add(dn)
      return next
    })
  }

  const toggleSelectAll = (checked) => {
    setSelectedDns(checked ? new Set(visibleGroups.map((g) => g.dn)) : new Set())
  }

  const openAddModal = () => {
    const defOu = ous.some((o) => o.dn === selectedOu) ? selectedOu : status?.default_ou || ''
    setGroupErr('')
    setSamTouched(false)
    setGroupForm({ ...EMPTY_GROUP_FORM, ou: defOu })
    setGroupModal({ mode: 'add' })
  }

  const openEditModal = () => {
    const target = selectedGroups[0]
    if (!target) return
    setGroupErr('')
    setSamTouched(true)
    setGroupForm({
      name: target.name || '',
      sam: target.sam || '',
      scope: target.scope || 'Global',
      group_type: target.group_type || 'Security',
      description: target.description || '',
      email: target.email || '',
      ou: target.ou || '',
    })
    setGroupModal({ mode: 'edit', dn: target.dn, name: target.name })
  }

  const saveGroupModal = async (e) => {
    e.preventDefault()
    setGroupSaving(true)
    setGroupErr('')
    let res
    if (groupModal.mode === 'add') {
      res = await apiRequest('/api/ad/groups', { method: 'POST', body: groupForm })
    } else {
      res = await apiRequest('/api/ad/groups', {
        method: 'PUT',
        body: {
          dn: groupModal.dn,
          ou: groupForm.ou,
          name: groupForm.name,
          sam: groupForm.sam,
          description: groupForm.description,
          email: groupForm.email,
        },
      })
    }
    setGroupSaving(false)
    if (!res.ok) {
      setGroupErr(res.error || 'Failed to save group.')
      return
    }
    toast(
      groupModal.mode === 'add'
        ? `AD group "${groupForm.name}" created.`
        : `AD group "${groupForm.name}" updated.`,
    )
    setGroupModal(null)
    await loadGroups(selectedOu, includeSub)
  }

  const searchCandidates = useCallback(async (q, kind, ouDn, onlyThisOu) => {
    setCandLoading(true)
    const params = new URLSearchParams({ q, kind })
    if (onlyThisOu && ouDn) {
      params.set('ou', ouDn)
    }
    const res = await apiRequest(`/api/ad/groups/candidates?${params.toString()}`)
    setCandLoading(false)
    setCandidates(res.ok && Array.isArray(res.data) ? res.data : [])
  }, [])

  const openMembersModal = async (dn) => {
    setMembersOpen(true)
    setMembersLoading(true)
    setMembersErr('')
    setDetailGroup(null)
    setOrigMembers(new Map())
    setAddedMembers(new Map())
    setRemovedKeys(new Set())
    setMemberFilterQ('')
    setCandQuery('')
    setCandKind('user')
    setSameOuOnly(true)
    setCandidates([])

    const res = await apiRequest(`/api/ad/groups/detail?dn=${encodeURIComponent(dn)}`)
    setMembersLoading(false)
    if (!res.ok || !res.data) {
      setMembersErr(res.error || 'Failed to load group members.')
      return
    }
    setDetailGroup(res.data)
    const map = new Map()
    for (const m of res.data.members || []) {
      map.set(normDn(m.dn), m)
    }
    setOrigMembers(map)
    if (canWrite) {
      searchCandidates('', 'user', res.data.ou, true)
    }
  }

  const isEffectiveMember = useCallback(
    (key) => (origMembers.has(key) && !removedKeys.has(key)) || addedMembers.has(key),
    [origMembers, removedKeys, addedMembers],
  )

  const availableCandidates = useMemo(() => {
    const selfKey = detailGroup ? normDn(detailGroup.dn) : ''
    return candidates.filter((c) => {
      const key = normDn(c.dn)
      return key !== selfKey && !isEffectiveMember(key)
    })
  }, [candidates, detailGroup, isEffectiveMember])

  const stageAddCandidate = (c) => {
    const key = normDn(c.dn)
    if (detailGroup && key === normDn(detailGroup.dn)) return
    if (removedKeys.has(key)) {
      setRemovedKeys((cur) => {
        const next = new Set(cur)
        next.delete(key)
        return next
      })
      return
    }
    if (!origMembers.has(key)) {
      setAddedMembers((cur) => {
        const next = new Map(cur)
        next.set(key, c)
        return next
      })
    }
  }

  const stageRemoveMember = (key) => {
    if (addedMembers.has(key)) {
      setAddedMembers((cur) => {
        const next = new Map(cur)
        next.delete(key)
        return next
      })
      return
    }
    setRemovedKeys((cur) => {
      const next = new Set(cur)
      next.add(key)
      return next
    })
  }

  const undoRemoveMember = (key) => {
    setRemovedKeys((cur) => {
      const next = new Set(cur)
      next.delete(key)
      return next
    })
  }

  const displayedMemberRows = useMemo(() => {
    const q = memberFilterQ.trim().toLowerCase()
    const rows = []
    for (const [k, m] of addedMembers.entries()) {
      rows.push({ k, m, state: 'add' })
    }
    for (const [k, m] of origMembers.entries()) {
      rows.push({ k, m, state: removedKeys.has(k) ? 'rem' : 'keep' })
    }
    if (!q) return rows
    return rows.filter(({ m }) =>
      [m.name, m.logon, m.email, m.description].some((v) =>
        String(v || '').toLowerCase().includes(q),
      ),
    )
  }, [addedMembers, origMembers, removedKeys, memberFilterQ])

  const effectiveMemberCount = origMembers.size - removedKeys.size + addedMembers.size

  const saveGroupMembers = async () => {
    if (!detailGroup) return
    const addDns = Array.from(addedMembers.values()).map((m) => m.dn)
    const removeDns = Array.from(removedKeys)
      .map((k) => origMembers.get(k)?.dn)
      .filter(Boolean)

    if (addDns.length === 0 && removeDns.length === 0) {
      setMembersOpen(false)
      return
    }
    setMembersSaving(true)
    setMembersErr('')
    const res = await apiRequest('/api/ad/groups/members', {
      method: 'PUT',
      body: { dn: detailGroup.dn, add_dns: addDns, remove_dns: removeDns },
    })
    setMembersSaving(false)
    if (!res.ok) {
      setMembersErr(res.error || 'Failed to update group members.')
      return
    }
    toast(`Group "${detailGroup.name}" members updated (+${res.data.added}, -${res.data.removed}).`)
    setMembersOpen(false)
    await loadGroups(selectedOu, includeSub)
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
                    {visibleGroups.length} of {groups.length} groups
                  </span>
                </div>
              ) : (
                <p>
                  {visibleGroups.length} of {groups.length} groups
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
              <button type="button" className="btn btn-sm" onClick={reloadAll}>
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
                placeholder="Filter by group name, description, email..."
                value={searchQ}
                onChange={(e) => setSearchQ(e.target.value)}
                aria-label="Filter AD groups"
              />
            </div>
            <select
              className="select"
              value={typeFilter}
              onChange={(e) => setTypeFilter(e.target.value)}
              aria-label="Filter group type"
            >
              <option value="">All types</option>
              <option value="Security">Security</option>
              <option value="Distribution">Distribution</option>
            </select>
            <select
              className="select"
              value={scopeFilter}
              onChange={(e) => setScopeFilter(e.target.value)}
              aria-label="Filter group scope"
            >
              <option value="">All scopes</option>
              <option value="Global">Global</option>
              <option value="Domain Local">Domain Local</option>
              <option value="Universal">Universal</option>
            </select>
            {(searchQ || typeFilter || scopeFilter) && (
              <button
                type="button"
                className="btn btn-sm"
                onClick={() => {
                  setSearchQ('')
                  setTypeFilter('')
                  setScopeFilter('')
                }}
              >
                Clear
              </button>
            )}
            <span className="count">
              Showing {visibleGroups.length} of {groups.length}
            </span>
          </div>

          <div className="table-wrap">
            {loadingGroups ? (
              <div className="empty">
                <p>Loading AD groups...</p>
              </div>
            ) : visibleGroups.length === 0 ? (
              <div className="empty">
                <Icon name="users" />
                <p>No AD groups found in this OU.</p>
              </div>
            ) : (
              <table className="table ad-table">
                <thead>
                  <tr>
                    <th className="ad-col-check">
                      <input
                        type="checkbox"
                        checked={allVisibleSelected}
                        aria-label="Select all groups"
                        onChange={(e) => toggleSelectAll(e.target.checked)}
                      />
                    </th>
                    <th className="sortable" onClick={() => toggleSort('name')}>
                      Name{sortIndicator('name')}
                    </th>
                    <th className="sortable" onClick={() => toggleSort('sam')}>
                      Group Name{sortIndicator('sam')}
                    </th>
                    <th className="sortable" onClick={() => toggleSort('scope')}>
                      Scope{sortIndicator('scope')}
                    </th>
                    <th className="sortable" onClick={() => toggleSort('group_type')}>
                      Type{sortIndicator('group_type')}
                    </th>
                    <th className="sortable" onClick={() => toggleSort('description')}>
                      Description{sortIndicator('description')}
                    </th>
                    <th className="sortable" onClick={() => toggleSort('email')}>
                      Email{sortIndicator('email')}
                    </th>
                    <th className="sortable" onClick={() => toggleSort('member_count', 'num')}>
                      Members{sortIndicator('member_count')}
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {visibleGroups.map((g) => {
                    const selected = selectedDns.has(g.dn)
                    return (
                      <tr
                        key={g.dn}
                        className={selected ? 'ad-row-selected' : ''}
                        onClick={() => {
                          if (!window.getSelection?.()?.toString()) toggleSelectGroup(g.dn)
                        }}
                        onDoubleClick={() => openMembersModal(g.dn)}
                      >
                        <td className="ad-col-check" data-label="Select" onClick={(e) => e.stopPropagation()}>
                          <input
                            type="checkbox"
                            checked={selected}
                            aria-label={`Select ${g.name}`}
                            onChange={() => toggleSelectGroup(g.dn)}
                          />
                        </td>
                        <td className="cell-main">
                          <strong>{g.name}</strong>
                          <small className="ad-mobile-sub">{g.sam}</small>
                        </td>
                        <td data-label="Group Name">
                          <span className="code-pill">{g.sam}</span>
                        </td>
                        <td data-label="Scope">{g.scope || '—'}</td>
                        <td data-label="Type">
                          <span className={`badge ${g.group_type === 'Security' ? 'badge-blue' : 'badge-amber'}`}>
                            {g.group_type || '—'}
                          </span>
                        </td>
                        <td data-label="Description">{g.description || '—'}</td>
                        <td data-label="Email">{g.email || '—'}</td>
                        <td data-label="Members">
                          <button
                            type="button"
                            className="btn btn-sm"
                            onClick={(e) => {
                              e.stopPropagation()
                              openMembersModal(g.dn)
                            }}
                          >
                            {g.member_count} {g.member_count === 1 ? 'member' : 'members'}
                          </button>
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
              title={!canWrite ? 'Read-only access: cannot add AD groups' : ''}
              onClick={openAddModal}
            >
              <Icon name="plus" /> Add Group
            </button>
            <button
              type="button"
              className="btn btn-sm"
              disabled={!canWrite || selectedGroups.length !== 1}
              title={!canWrite ? 'Read-only access: cannot edit AD groups' : ''}
              onClick={openEditModal}
            >
              <Icon name="edit" /> Edit Group
            </button>
            <button
              type="button"
              className="btn btn-sm"
              disabled={selectedGroups.length !== 1}
              onClick={() => openMembersModal(selectedGroups[0].dn)}
            >
              <Icon name="users" /> Manage Members
            </button>
            <span className="ad-sel-count">{selectedGroups.length} selected</span>
          </div>
        </div>
      </div>

      {groupModal && (
        <Modal
          wide
          title={groupModal.mode === 'add' ? 'Add AD Group' : `Edit Group: ${groupModal.name}`}
          onClose={() => setGroupModal(null)}
          footer={
            <>
              <button type="button" className="btn" onClick={() => setGroupModal(null)}>
                Cancel
              </button>
              <button type="submit" form="ad-group-form" className="btn btn-primary" disabled={groupSaving}>
                {groupSaving ? 'Saving...' : groupModal.mode === 'add' ? 'Create Group' : 'Save Changes'}
              </button>
            </>
          }
        >
          <form id="ad-group-form" onSubmit={saveGroupModal}>
            {groupErr && <div className="notice err">{groupErr}</div>}
            <div className="grid-2">
              <div className="field">
                <label>Group Name (CN) *</label>
                <input
                  className="input"
                  required
                  maxLength={64}
                  value={groupForm.name}
                  onChange={(e) => {
                    const name = e.target.value
                    setGroupForm((f) => ({
                      ...f,
                      name,
                      sam: groupModal.mode === 'add' && !samTouched ? name.trim() : f.sam,
                    }))
                  }}
                />
              </div>
              <div className="field">
                <label>Group Name (Pre-Windows 2000) *</label>
                <input
                  className="input"
                  required
                  maxLength={256}
                  value={groupForm.sam}
                  onChange={(e) => {
                    setSamTouched(true)
                    setGroupForm((f) => ({ ...f, sam: e.target.value }))
                  }}
                />
              </div>
              <div className="field">
                <label>Group Scope</label>
                {groupModal.mode === 'add' ? (
                  <select
                    className="select"
                    value={groupForm.scope}
                    onChange={(e) => setGroupForm((f) => ({ ...f, scope: e.target.value }))}
                  >
                    <option value="Global">Global</option>
                    <option value="Domain Local">Domain Local</option>
                    <option value="Universal">Universal</option>
                  </select>
                ) : (
                  <input className="input" value={groupForm.scope} disabled />
                )}
              </div>
              <div className="field">
                <label>Group Type</label>
                {groupModal.mode === 'add' ? (
                  <select
                    className="select"
                    value={groupForm.group_type}
                    onChange={(e) => setGroupForm((f) => ({ ...f, group_type: e.target.value }))}
                  >
                    <option value="Security">Security</option>
                    <option value="Distribution">Distribution</option>
                  </select>
                ) : (
                  <input className="input" value={groupForm.group_type} disabled />
                )}
              </div>
              <div className="field">
                <label>Description</label>
                <input
                  className="input"
                  value={groupForm.description}
                  onChange={(e) => setGroupForm((f) => ({ ...f, description: e.target.value }))}
                />
              </div>
              <div className="field">
                <label>Email</label>
                <input
                  type="email"
                  className="input"
                  value={groupForm.email}
                  onChange={(e) => setGroupForm((f) => ({ ...f, email: e.target.value }))}
                />
              </div>
            </div>
            <div className="field">
              <label>{groupModal.mode === 'add' ? 'Target OU *' : 'Move to OU'}</label>
              <select
                className="select"
                required
                value={groupForm.ou}
                onChange={(e) => setGroupForm((f) => ({ ...f, ou: e.target.value }))}
              >
                {ous.map((o) => (
                  <option key={o.dn} value={o.dn}>
                    {formatShortOu(o.dn)}
                  </option>
                ))}
              </select>
            </div>
          </form>
        </Modal>
      )}

      {membersOpen && (
        <Modal
          wide
          title={`Manage Members${detailGroup ? `: ${detailGroup.name}` : ''}`}
          subtitle={detailGroup ? `${detailGroup.sam} · ${detailGroup.scope || '—'} · ${detailGroup.group_type || '—'}` : ''}
          onClose={() => setMembersOpen(false)}
          footer={
            <>
              <button type="button" className="btn" onClick={() => setMembersOpen(false)}>
                Close
              </button>
              {canWrite && detailGroup && (
                <button
                  type="button"
                  className="btn btn-primary"
                  disabled={membersSaving}
                  onClick={saveGroupMembers}
                >
                  {membersSaving ? 'Saving...' : 'Save Changes'}
                </button>
              )}
            </>
          }
        >
          {membersLoading ? (
            <div className="empty">
              <p>Loading group members...</p>
            </div>
          ) : membersErr ? (
            <div className="notice err">{membersErr}</div>
          ) : detailGroup ? (
            <div className="ad-members-modal">
              {canWrite && (
                <div className="ad-lookup-box">
                  <div className="ad-lookup-bar">
                    <input
                      className="input"
                      placeholder="Search AD user to add..."
                      value={candQuery}
                      onChange={(e) => setCandQuery(e.target.value)}
                      onKeyDown={(e) => {
                        if (e.key === 'Enter') {
                          e.preventDefault()
                          searchCandidates(candQuery, candKind, detailGroup.ou, sameOuOnly)
                        }
                      }}
                    />
                    <select
                      className="select"
                      value={candKind}
                      onChange={(e) => {
                        const kind = e.target.value
                        setCandKind(kind)
                        searchCandidates(candQuery, kind, detailGroup.ou, sameOuOnly)
                      }}
                    >
                      <option value="user">Users</option>
                      <option value="all">All</option>
                      <option value="group">Groups</option>
                    </select>
                    <label className="ad-check-inline" title="Only search inside the OU where this group lives">
                      <input
                        type="checkbox"
                        checked={sameOuOnly}
                        onChange={(e) => {
                          const next = e.target.checked
                          setSameOuOnly(next)
                          searchCandidates(candQuery, candKind, detailGroup.ou, next)
                        }}
                      />
                      <span>This OU only</span>
                    </label>
                    <button
                      type="button"
                      className="btn btn-primary btn-sm"
                      disabled={candLoading}
                      onClick={() => searchCandidates(candQuery, candKind, detailGroup.ou, sameOuOnly)}
                    >
                      {candLoading ? 'Searching...' : 'Search'}
                    </button>
                  </div>
                  <div className="ad-scroll-box">
                    <table className="table ad-compact-table">
                      <thead>
                        <tr>
                          <th>Non-Member Candidates ({availableCandidates.length})</th>
                          <th>Description</th>
                          <th>Action</th>
                        </tr>
                      </thead>
                      <tbody>
                        {availableCandidates.map((c) => (
                          <tr key={c.dn}>
                            <td className="cell-main">
                              <strong>{principalTitle(c)}</strong>
                              {principalSub(c) && <small className="ad-sub-meta">{principalSub(c)}</small>}
                            </td>
                            <td data-label="Description">{c.description || '—'}</td>
                            <td data-label="Action">
                              <button
                                type="button"
                                className="btn btn-sm"
                                onClick={() => stageAddCandidate(c)}
                              >
                                + Add
                              </button>
                            </td>
                          </tr>
                        ))}
                        {availableCandidates.length === 0 && (
                          <tr>
                            <td colSpan={3} className="empty">
                              No non-member candidates found{sameOuOnly ? ' in this OU' : ''}.
                            </td>
                          </tr>
                        )}
                      </tbody>
                    </table>
                  </div>
                </div>
              )}

              <div className="ad-members-header">
                <div>
                  <strong>Current Members ({effectiveMemberCount})</strong>
                  {addedMembers.size > 0 && (
                    <span className="badge badge-green" style={{ marginLeft: 8 }}>
                      +{addedMembers.size}
                    </span>
                  )}
                  {removedKeys.size > 0 && (
                    <span className="badge badge-red" style={{ marginLeft: 6 }}>
                      -{removedKeys.size}
                    </span>
                  )}
                </div>
                <input
                  type="search"
                  className="input ad-member-filter"
                  placeholder="Filter current members..."
                  value={memberFilterQ}
                  onChange={(e) => setMemberFilterQ(e.target.value)}
                />
              </div>

              <div className="ad-scroll-box">
                <table className="table ad-compact-table">
                  <thead>
                    <tr>
                      <th>Account</th>
                      <th>Description</th>
                      {canWrite && <th>Action</th>}
                    </tr>
                  </thead>
                  <tbody>
                    {displayedMemberRows.map((row) => (
                      <tr
                        key={row.k}
                        className={
                          row.state === 'add' ? 'ad-staged-add' : row.state === 'rem' ? 'ad-staged-rem' : ''
                        }
                      >
                        <td className="cell-main">
                          <strong>{principalTitle(row.m)}</strong>
                          {principalSub(row.m) && <small className="ad-sub-meta">{principalSub(row.m)}</small>}
                        </td>
                        <td data-label="Description">{row.m.description || '—'}</td>
                        {canWrite && (
                          <td data-label="Action">
                            {row.state === 'add' ? (
                              <div className="ad-member-act">
                                <span className="badge badge-green">New</span>
                                <button
                                  type="button"
                                  className="btn btn-sm"
                                  onClick={() => stageRemoveMember(row.k)}
                                >
                                  Undo
                                </button>
                              </div>
                            ) : row.state === 'rem' ? (
                              <div className="ad-member-act">
                                <span className="badge badge-red">Removing</span>
                                <button
                                  type="button"
                                  className="btn btn-sm"
                                  onClick={() => undoRemoveMember(row.k)}
                                >
                                  Undo
                                </button>
                              </div>
                            ) : (
                              <button
                                type="button"
                                className="btn btn-danger btn-sm"
                                onClick={() => stageRemoveMember(row.k)}
                              >
                                Remove
                              </button>
                            )}
                          </td>
                        )}
                      </tr>
                    ))}
                    {displayedMemberRows.length === 0 && (
                      <tr>
                        <td colSpan={canWrite ? 3 : 2} className="empty">
                          {origMembers.size + addedMembers.size > 0
                            ? 'No matching members.'
                            : 'This group has no members yet.'}
                        </td>
                      </tr>
                    )}
                  </tbody>
                </table>
              </div>
            </div>
          ) : null}
        </Modal>
      )}
    </>
  )
}
