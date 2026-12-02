// Helpers for Active Directory Distinguished Names, OU trees, passwords, and sorting.

export function parentOfDn(dn) {
  if (!dn) return ''
  for (let i = 0; i < dn.length; i += 1) {
    if (dn[i] === '\\') {
      i += 1
      continue
    }
    if (dn[i] === ',') return dn.slice(i + 1)
  }
  return ''
}

export function normDn(dn) {
  if (!dn) return ''
  const parts = []
  let cur = ''
  for (let i = 0; i < dn.length; i += 1) {
    if (dn[i] === '\\' && i + 1 < dn.length) {
      cur += dn[i] + dn[i + 1]
      i += 1
      continue
    }
    if (dn[i] === ',') {
      parts.push(cur.trim())
      cur = ''
      continue
    }
    cur += dn[i]
  }
  parts.push(cur.trim())
  return parts.join(',').toLowerCase()
}

export function buildOuTreeRows(ous, openDns) {
  const out = []
  const childrenOf = (dn) =>
    ous
      .filter((o) => !o.root && parentOfDn(o.dn).toLowerCase() === dn.toLowerCase())
      .sort((a, b) => a.name.localeCompare(b.name))

  const walk = (ou, depth, isLast, guides) => {
    const kids = childrenOf(ou.dn)
    const isOpen = openDns.has(ou.dn)
    out.push({
      ou,
      depth,
      hasKids: kids.length > 0,
      childCount: kids.length,
      isOpen,
      isLast,
      guides,
    })
    if (isOpen) {
      const childGuides = depth > 0 ? [...guides, !isLast] : []
      kids.forEach((child, idx) => {
        walk(child, depth + 1, idx === kids.length - 1, childGuides)
      })
    }
  }

  const roots = ous.filter((o) => o.root)
  roots.forEach((root, idx) => {
    walk(root, 0, idx === roots.length - 1, [])
  })
  return out
}

export function getOuBreadcrumb(ous, targetDn) {
  if (!targetDn) return []
  const byDn = new Map()
  for (const o of ous) byDn.set(o.dn.toLowerCase(), o)
  const trail = []
  let cur = targetDn
  const seen = new Set()
  while (cur) {
    const key = cur.toLowerCase()
    if (seen.has(key)) break
    seen.add(key)
    const match = byDn.get(key)
    if (!match) break
    trail.unshift(match)
    if (match.root) break
    cur = parentOfDn(match.dn)
  }
  return trail
}

export function isOuAncestor(ancestorDn, descendantDn) {
  if (!ancestorDn || !descendantDn) return false
  const a = ancestorDn.toLowerCase()
  const d = descendantDn.toLowerCase()
  return d !== a && d.endsWith(`,${a}`)
}

export function genAdPassword(len = 12) {
  const sets = ['ABCDEFGHJKLMNPQRSTUVWXYZ', 'abcdefghijkmnopqrstuvwxyz', '23456789', '!@#$%&*?']
  const all = sets.join('')
  const rnd = (n) => {
    const arr = new Uint32Array(1)
    crypto.getRandomValues(arr)
    return arr[0] % n
  }
  const out = sets.map((s) => s[rnd(s.length)])
  while (out.length < len) {
    out.push(all[rnd(all.length)])
  }
  for (let i = out.length - 1; i > 0; i -= 1) {
    const j = rnd(i + 1)
    ;[out[i], out[j]] = [out[j], out[i]]
  }
  return out.join('')
}

export function adStatusBadgeClass(status) {
  if (status === 'Active') return 'badge-green'
  if (status === 'Locked') return 'badge-amber'
  if (status === 'Password Expired') return 'badge-red'
  return 'badge-gray'
}

export function formatShortOu(dn) {
  return (dn || '').split(',').slice(0, 3).join(',')
}

export function sortItems(items, sortState) {
  if (!sortState.key) return items
  const dir = sortState.dir === 'desc' ? -1 : 1
  return [...items].sort((a, b) => {
    const va = a[sortState.key]
    const vb = b[sortState.key]
    if (sortState.type === 'num') {
      return ((Number(va) || 0) - (Number(vb) || 0)) * dir
    }
    return String(va || '').localeCompare(String(vb || '')) * dir
  })
}
