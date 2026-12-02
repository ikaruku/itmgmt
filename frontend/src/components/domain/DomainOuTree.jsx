import { useMemo, useState } from 'react'
import Icon from '../Icon'
import { buildOuTreeRows, getOuBreadcrumb, isOuAncestor, parentOfDn } from '../../utils/adHelpers'

export default function DomainOuTree({ ous, selectedOu, openDns, loading, treeError, onSelect, onToggle, onSetOpenDns }) {
  const [ouSearch, setOuSearch] = useState('')

  const parentDnSet = useMemo(() => {
    const set = new Set()
    const ouMap = new Set(ous.map((o) => o.dn.toLowerCase()))
    for (const o of ous) {
      if (o.root) continue
      const p = parentOfDn(o.dn).toLowerCase()
      if (p && ouMap.has(p)) set.add(p)
    }
    return set
  }, [ous])

  const hasAnyExpandable = useMemo(
    () => ous.some((o) => !o.root && parentDnSet.has(o.dn.toLowerCase())),
    [ous, parentDnSet],
  )

  const allExpanded = useMemo(() => {
    const expandable = ous.filter((o) => !o.root && parentDnSet.has(o.dn.toLowerCase()))
    if (expandable.length === 0) return false
    return expandable.every((o) => openDns.has(o.dn))
  }, [ous, parentDnSet, openDns])

  const treeRows = useMemo(() => buildOuTreeRows(ous, openDns), [ous, openDns])

  const filteredRows = useMemo(() => {
    const q = ouSearch.trim().toLowerCase()
    if (!q) return null
    return ous
      .filter((o) => o.name.toLowerCase().includes(q) || o.dn.toLowerCase().includes(q))
      .map((ou) => {
        const trail = getOuBreadcrumb(ous, ou.dn)
        const parentPath = trail.slice(0, -1).map((x) => x.name).join(' › ')
        return {
          ou,
          hasKids: parentDnSet.has(ou.dn.toLowerCase()),
          parentPath,
        }
      })
  }, [ous, ouSearch, parentDnSet])

  const toggleExpandAll = () => {
    const next = new Set()
    for (const o of ous) {
      if (o.root) next.add(o.dn)
    }
    if (!allExpanded) {
      for (const o of ous) {
        if (parentDnSet.has(o.dn.toLowerCase())) next.add(o.dn)
      }
    }
    onSetOpenDns(next)
  }

  const selectFiltered = (ou) => {
    const trail = getOuBreadcrumb(ous, ou.dn)
    if (trail.length > 1) {
      const next = new Set(openDns)
      for (const anc of trail.slice(0, -1)) next.add(anc.dn)
      onSetOpenDns(next)
    }
    onSelect(ou.dn)
  }

  return (
    <div className="card ad-tree">
      <div className="ad-panel-head">
        <div>
          <h3>Organizational Units</h3>
          <p>{loading ? 'Loading...' : `${ous.length} OUs`}</p>
        </div>
        {hasAnyExpandable && !ouSearch.trim() && (
          <button
            type="button"
            className="btn btn-sm"
            title={allExpanded ? 'Collapse sub-directories' : 'Expand all directories'}
            onClick={toggleExpandAll}
          >
            {allExpanded ? 'Collapse' : 'Expand all'}
          </button>
        )}
      </div>

      {ous.length > 8 && (
        <div className="ad-tree-search">
          <div className="input-icon">
            <Icon name="search" />
            <input
              type="search"
              className="input"
              placeholder="Filter OUs..."
              value={ouSearch}
              onChange={(e) => setOuSearch(e.target.value)}
              aria-label="Filter organizational units"
            />
          </div>
        </div>
      )}

      <div className="ad-tree-body">
        {treeError ? (
          <div className="notice err">{treeError}</div>
        ) : filteredRows !== null ? (
          filteredRows.length === 0 ? (
            <p className="card-sub" style={{ padding: 10 }}>
              No matching OU.
            </p>
          ) : (
            filteredRows.map((item) => (
              <div
                key={item.ou.dn}
                className={`ad-node ad-node-flat ${item.ou.dn === selectedOu ? 'sel' : ''} ${
                  item.hasKids || item.ou.root ? 'is-parent' : 'is-leaf'
                }`}
              >
                {(item.ou.root || item.hasKids) && (
                  <span
                    className={`ad-folder-ico ${item.ou.dn === selectedOu ? 'is-open' : ''} ${
                      item.ou.root ? 'is-root' : ''
                    }`}
                  >
                    <Icon name={item.ou.root ? 'building' : 'folder'} />
                  </span>
                )}
                <button
                  type="button"
                  className="ad-node-label ad-node-label-col"
                  title={item.parentPath ? `${item.parentPath} › ${item.ou.name}` : item.ou.name}
                  onClick={() => selectFiltered(item.ou)}
                >
                  <span className="ad-node-name">{item.ou.name}</span>
                  {item.parentPath && <small className="ad-node-path">{item.parentPath}</small>}
                </button>
              </div>
            ))
          )
        ) : treeRows.length === 0 ? (
          <p className="card-sub" style={{ padding: 10 }}>
            No OUs found.
          </p>
        ) : (
          treeRows.map((item) => {
            const activeChild = isOuAncestor(item.ou.dn, selectedOu)
            return (
              <div
                key={item.ou.dn}
                className={`ad-node ${item.ou.dn === selectedOu ? 'sel' : ''} ${
                  item.ou.root ? 'is-root' : ''
                } ${item.hasKids || item.ou.root ? 'is-parent' : 'is-leaf'} ${
                  item.isOpen ? 'is-open' : ''
                } ${activeChild ? 'has-active-child' : ''}`}
              >
                {item.guides.map((cont, gi) => (
                  <span key={gi} className={`ad-guide ${cont ? 'cont' : ''}`} aria-hidden="true" />
                ))}
                {item.depth > 0 && (
                  <span className={`ad-branch ${item.isLast ? 'is-last' : ''}`} aria-hidden="true" />
                )}
                {item.hasKids ? (
                  <button
                    type="button"
                    className="ad-node-toggle"
                    aria-label={item.isOpen ? 'Collapse OU' : 'Expand OU'}
                    aria-expanded={item.isOpen}
                    onClick={() => onToggle(item.ou.dn)}
                  >
                    <Icon name={item.isOpen ? 'chevronDown' : 'chevronRight'} />
                  </button>
                ) : (
                  <span className="ad-node-spacer" aria-hidden="true" />
                )}
                {(item.ou.root || item.hasKids) && (
                  <span
                    className={`ad-folder-ico ${item.isOpen ? 'is-open' : ''} ${
                      item.ou.root ? 'is-root' : ''
                    }`}
                    aria-hidden="true"
                  >
                    <Icon name={item.ou.root ? 'building' : item.isOpen ? 'folderOpen' : 'folder'} />
                  </span>
                )}
                <button
                  type="button"
                  className="ad-node-label"
                  title={item.ou.name}
                  onClick={() => onSelect(item.ou.dn)}
                >
                  {item.ou.name}
                </button>
                {item.hasKids && (
                  <span className="ad-node-count" title={`${item.childCount} sub-OUs`}>
                    {item.childCount}
                  </span>
                )}
              </div>
            )
          })
        )}
      </div>
    </div>
  )
}
