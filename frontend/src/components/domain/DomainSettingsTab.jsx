import { useEffect, useState } from 'react'
import { apiRequest } from '../../api/client'
import { useApp } from '../../store/AppContext'
import Icon from '../Icon'
import { parentOfDn } from '../../utils/adHelpers'

const DEFAULT_FORM = {
  dc_host: '',
  dc_backup: '',
  port: 636,
  security: 'ldaps',
  verify_cert: false,
  ca_cert: '',
  timeout: 10,
  domain: '',
  netbios: '',
  managed_ous: [],
  bind_user: '',
  upn_suffix: '',
  default_ou: '',
  logon_format: '{first}.{last}',
  password_min_length: 8,
  must_change: true,
  enable_new: true,
}

export default function DomainSettingsTab({ onSaved }) {
  const { toast } = useApp()

  const [form, setForm] = useState(DEFAULT_FORM)
  const [managedOusText, setManagedOusText] = useState('')
  const [passwordSet, setPasswordSet] = useState(false)
  const [bindPassword, setBindPassword] = useState('')
  const [showBindPassword, setShowBindPassword] = useState(false)

  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [testing, setTesting] = useState(false)
  const [error, setError] = useState('')
  const [testMsg, setTestMsg] = useState('')

  // Domain OU browser
  const [browseOpen, setBrowseOpen] = useState(false)
  const [browseLoading, setBrowseLoading] = useState(false)
  const [browseErr, setBrowseErr] = useState('')
  const [browseBase, setBrowseBase] = useState('')
  const [browseItems, setBrowseItems] = useState([])

  useEffect(() => {
    let cancelled = false
    ;(async () => {
      setLoading(true)
      const res = await apiRequest('/api/ad/config')
      if (cancelled) return
      setLoading(false)
      if (!res.ok || !res.data) {
        setError(res.error || 'Failed to load AD configuration.')
        return
      }
      const d = res.data
      setForm({ ...DEFAULT_FORM, ...d })
      setManagedOusText((d.managed_ous || []).join('\n'))
      setPasswordSet(Boolean(d.password_set))
    })()
    return () => {
      cancelled = true
    }
  }, [])

  const buildPayload = () => {
    const managedOus = managedOusText
      .split(/\r?\n/)
      .map((s) => s.trim())
      .filter(Boolean)
    return {
      ...form,
      port: Number(form.port) || 636,
      timeout: Number(form.timeout) || 10,
      password_min_length: Number(form.password_min_length) || 8,
      managed_ous: managedOus,
    }
  }

  const handleSave = async (e) => {
    e.preventDefault()
    setSaving(true)
    setError('')
    setTestMsg('')
    const payload = buildPayload()
    if (bindPassword) {
      payload.bind_password = bindPassword
    }
    const res = await apiRequest('/api/ad/config', {
      method: 'PUT',
      body: payload,
    })
    setSaving(false)
    if (!res.ok) {
      setError(res.error || 'Failed to save AD settings.')
      return
    }
    setPasswordSet(Boolean(res.data?.password_set))
    setBindPassword('')
    toast('Domain Management settings saved.')
    if (onSaved) onSaved()
  }

  const handleTest = async () => {
    setTesting(true)
    setError('')
    setTestMsg('')
    const res = await apiRequest('/api/ad/test', {
      method: 'POST',
      body: {
        ...buildPayload(),
        bind_password: bindPassword || null,
      },
    })
    setTesting(false)
    if (!res.ok) {
      setError(res.error || 'Connection test failed.')
      return
    }
    setTestMsg(
      `Connected to ${res.data.server}: ${res.data.ous} OU(s), ${res.data.users} user(s) inside Managed OUs.`,
    )
    toast('Active Directory connection succeeded.')
  }

  const browseDomain = async (base = '') => {
    setBrowseOpen(true)
    setBrowseLoading(true)
    setBrowseErr('')
    const res = await apiRequest(`/api/ad/browse?base=${encodeURIComponent(base)}`)
    setBrowseLoading(false)
    if (!res.ok || !res.data) {
      setBrowseErr(res.error || 'Failed to browse domain OUs.')
      return
    }
    setBrowseBase(res.data.base || '')
    setBrowseItems(res.data.items || [])
  }

  const addManagedOu = (dn) => {
    const cur = managedOusText
      .split(/\r?\n/)
      .map((s) => s.trim())
      .filter(Boolean)
    if (!cur.includes(dn)) {
      setManagedOusText([...cur, dn].join('\n'))
    }
  }

  if (loading) {
    return (
      <div className="card card-pad">
        <p className="card-sub">Loading AD settings...</p>
      </div>
    )
  }

  return (
    <form className="ad-settings-form" onSubmit={handleSave}>
      {error && (
        <div className="notice err" role="alert">
          <Icon name="alert" />
          <span>{error}</span>
        </div>
      )}
      {testMsg && (
        <div className="notice ok" role="status">
          <Icon name="check" />
          <span>{testMsg}</span>
        </div>
      )}

      <div className="ad-settings-actions">
        <span className="card-sub" style={{ marginRight: 'auto' }}>
          All parameters on this page are saved directly to <code>backend/.env</code> (not in PostgreSQL).
        </span>
        <button type="button" className="btn" disabled={testing} onClick={handleTest}>
          <Icon name="activity" /> {testing ? 'Testing...' : 'Test Connection'}
        </button>
        <button type="submit" className="btn btn-primary" disabled={saving}>
          <Icon name="check" /> {saving ? 'Saving...' : 'Save Settings'}
        </button>
      </div>

      <div className="card card-pad">
        <div className="card-head">
          <div>
            <h3 className="card-title">Domain Controller Connection</h3>
            <p className="card-sub">LDAP / LDAPS endpoint used to manage Active Directory.</p>
          </div>
        </div>
        <div className="grid-2">
          <div className="field">
            <label>Primary DC Host / IP *</label>
            <input
              className="input"
              required
              placeholder="dc01.example.com"
              value={form.dc_host}
              onChange={(e) => setForm((f) => ({ ...f, dc_host: e.target.value }))}
            />
          </div>
          <div className="field">
            <label>Backup DC Host (optional)</label>
            <input
              className="input"
              placeholder="dc02.example.com"
              value={form.dc_backup}
              onChange={(e) => setForm((f) => ({ ...f, dc_backup: e.target.value }))}
            />
          </div>
          <div className="field">
            <label>Security</label>
            <select
              className="select"
              value={form.security}
              onChange={(e) => {
                const sec = e.target.value
                setForm((f) => ({ ...f, security: sec, port: sec === 'ldaps' ? 636 : 389 }))
              }}
            >
              <option value="ldaps">LDAPS (SSL/TLS - Port 636)</option>
              <option value="starttls">StartTLS (Port 389)</option>
              <option value="none">Plain LDAP (Read-only, no password ops)</option>
            </select>
          </div>
          <div className="field">
            <label>Port</label>
            <input
              type="number"
              className="input"
              min={1}
              max={65535}
              value={form.port}
              onChange={(e) => setForm((f) => ({ ...f, port: e.target.value }))}
            />
          </div>
          <div className="field">
            <label>Timeout (seconds)</label>
            <input
              type="number"
              className="input"
              min={2}
              max={120}
              value={form.timeout}
              onChange={(e) => setForm((f) => ({ ...f, timeout: e.target.value }))}
            />
          </div>
          <div className="field">
            <label>TLS Certificate</label>
            <label className="ad-check-inline" style={{ marginTop: 8 }}>
              <input
                type="checkbox"
                checked={form.verify_cert}
                onChange={(e) => setForm((f) => ({ ...f, verify_cert: e.target.checked }))}
              />
              <span>Verify DC TLS certificate</span>
            </label>
          </div>
        </div>
        {form.verify_cert && (
          <div className="field" style={{ marginBottom: 0 }}>
            <label>CA Certificate (PEM, optional)</label>
            <textarea
              className="input ad-textarea"
              rows={3}
              placeholder="-----BEGIN CERTIFICATE-----"
              value={form.ca_cert}
              onChange={(e) => setForm((f) => ({ ...f, ca_cert: e.target.value }))}
            />
          </div>
        )}
      </div>

      <div className="card card-pad">
        <div className="card-head">
          <div>
            <h3 className="card-title">Domain & Managed OUs Scope</h3>
            <p className="card-sub">Only users and groups inside Managed OUs can be viewed or modified.</p>
          </div>
        </div>
        <div className="grid-2">
          <div className="field">
            <label>Domain FQDN *</label>
            <input
              className="input"
              required
              placeholder="example.com"
              value={form.domain}
              onChange={(e) => setForm((f) => ({ ...f, domain: e.target.value }))}
            />
          </div>
          <div className="field">
            <label>NetBIOS Name</label>
            <input
              className="input"
              placeholder="EXAMPLE"
              value={form.netbios}
              onChange={(e) => setForm((f) => ({ ...f, netbios: e.target.value }))}
            />
          </div>
        </div>
        <div className="field">
          <label>Managed OUs * (one DN per line)</label>
          <textarea
            className="input ad-textarea"
            rows={4}
            placeholder="OU=Department,DC=example,DC=com"
            value={managedOusText}
            onChange={(e) => setManagedOusText(e.target.value)}
          />
          <div className="ad-browse-trigger">
            <button type="button" className="btn btn-sm" onClick={() => browseDomain('')}>
              <Icon name="folderOpen" /> Browse Domain OUs...
            </button>
          </div>
        </div>

        {browseOpen && (
          <div className="ad-lookup-box">
            {browseLoading ? (
              <p className="card-sub">Loading domain OUs...</p>
            ) : browseErr ? (
              <div className="notice err" style={{ marginBottom: 0 }}>
                {browseErr}
              </div>
            ) : (
              <>
                <div className="ad-browse-bar">
                  <strong className="code-pill">{browseBase}</strong>
                  {browseBase.startsWith('OU=') && (
                    <button
                      type="button"
                      className="btn btn-sm"
                      onClick={() => addManagedOu(browseBase)}
                    >
                      + Use this OU
                    </button>
                  )}
                  {parentOfDn(browseBase) && (
                    <button
                      type="button"
                      className="btn btn-sm"
                      onClick={() => browseDomain(parentOfDn(browseBase))}
                    >
                      Up
                    </button>
                  )}
                </div>
                {browseItems.length === 0 ? (
                  <p className="card-sub">No child OUs under this container.</p>
                ) : (
                  <div className="ad-browse-list">
                    {browseItems.map((item) => (
                      <div key={item.dn} className="ad-browse-item">
                        <button
                          type="button"
                          className="btn btn-sm"
                          onClick={() => browseDomain(item.dn)}
                        >
                          <Icon name="folder" /> {item.name}
                        </button>
                        <button
                          type="button"
                          className="btn btn-sm"
                          onClick={() => addManagedOu(item.dn)}
                        >
                          + Use
                        </button>
                      </div>
                    ))}
                  </div>
                )}
              </>
            )}
          </div>
        )}
      </div>

      <div className="card card-pad">
        <div className="card-head">
          <div>
            <h3 className="card-title">Service Account</h3>
            <p className="card-sub">
              The bind password is stored strictly in <code>backend/.env</code> (<code>AD_BIND_PASSWORD</code>) and never saved in PostgreSQL.
            </p>
          </div>
          <span className={`badge ${passwordSet ? 'badge-green' : 'badge-amber'}`}>
            <span className="dot" />
            {passwordSet ? 'AD_BIND_PASSWORD configured' : 'AD_BIND_PASSWORD not set in .env'}
          </span>
        </div>
        <div className="grid-2">
          <div className="field">
            <label>Bind Username *</label>
            <input
              className="input"
              required
              autoComplete="off"
              placeholder="svc_portal@example.com"
              value={form.bind_user}
              onChange={(e) => setForm((f) => ({ ...f, bind_user: e.target.value }))}
            />
          </div>
          <div className="field">
            <label>Password {passwordSet ? '(saved in .env)' : '*'}</label>
            <div className="input-wrap">
              <input
                type={showBindPassword ? 'text' : 'password'}
                className="input"
                required={!passwordSet}
                autoComplete="new-password"
                placeholder={
                  passwordSet
                    ? 'Leave blank to keep current AD_BIND_PASSWORD'
                    : 'Enter service account password'
                }
                value={bindPassword}
                onChange={(e) => setBindPassword(e.target.value)}
              />
              <button
                type="button"
                className="btn-icon"
                onClick={() => setShowBindPassword((v) => !v)}
                aria-label={showBindPassword ? 'Hide password' : 'Show password'}
              >
                <Icon name={showBindPassword ? 'eyeOff' : 'eye'} />
              </button>
            </div>
            <span className="hint">
              Saved directly to <code>AD_BIND_PASSWORD</code> in <code>backend/.env</code>; never stored in PostgreSQL.
            </span>
          </div>
        </div>
      </div>

      <div className="card card-pad">
        <div className="card-head">
          <div>
            <h3 className="card-title">User Creation Defaults</h3>
          </div>
        </div>
        <div className="grid-2">
          <div className="field">
            <label>UPN Suffix</label>
            <input
              className="input"
              placeholder="@example.com"
              value={form.upn_suffix}
              onChange={(e) => setForm((f) => ({ ...f, upn_suffix: e.target.value }))}
            />
          </div>
          <div className="field">
            <label>Default OU for New Users</label>
            <input
              className="input"
              placeholder="OU=Staff,DC=example,DC=com"
              value={form.default_ou}
              onChange={(e) => setForm((f) => ({ ...f, default_ou: e.target.value }))}
            />
          </div>
          <div className="field">
            <label>Logon Name Format</label>
            <input
              className="input"
              value={form.logon_format}
              onChange={(e) => setForm((f) => ({ ...f, logon_format: e.target.value }))}
            />
            <span className="hint">Tokens: {'{first}'} {'{last}'} {'{f}'}</span>
          </div>
          <div className="field">
            <label>Password Min. Length</label>
            <input
              type="number"
              className="input"
              min={1}
              max={64}
              value={form.password_min_length}
              onChange={(e) => setForm((f) => ({ ...f, password_min_length: e.target.value }))}
            />
          </div>
        </div>
        <div className="ad-check-stack">
          <label className="ad-check-inline">
            <input
              type="checkbox"
              checked={form.must_change}
              onChange={(e) => setForm((f) => ({ ...f, must_change: e.target.checked }))}
            />
            <span>Require password change at next logon (default)</span>
          </label>
          <label className="ad-check-inline">
            <input
              type="checkbox"
              checked={form.enable_new}
              onChange={(e) => setForm((f) => ({ ...f, enable_new: e.target.checked }))}
            />
            <span>Enable new accounts by default</span>
          </label>
        </div>
      </div>
    </form>
  )
}
