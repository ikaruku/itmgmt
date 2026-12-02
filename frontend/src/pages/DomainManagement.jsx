import { useCallback, useEffect, useState } from 'react'
import { apiRequest } from '../api/client'
import { useApp } from '../store/AppContext'
import Icon from '../components/Icon'
import DomainDirectoryTab from '../components/domain/DomainDirectoryTab'
import DomainGroupsTab from '../components/domain/DomainGroupsTab'
import DomainSettingsTab from '../components/domain/DomainSettingsTab'

export default function DomainManagement() {
  const { user, can, adVersion } = useApp()
  const canWrite = can('domain_management', 'write')
  const isSuperadmin = Boolean(user?.isSuperadmin)

  const [tab, setTab] = useState('directory')
  const [status, setStatus] = useState(null)
  const [statusError, setStatusError] = useState('')

  const loadStatus = useCallback(async () => {
    const res = await apiRequest('/api/ad/status')
    if (!res.ok) {
      setStatusError(res.error || 'Failed to load Domain Management status.')
      return
    }
    setStatusError('')
    setStatus(res.data)
  }, [])

  useEffect(() => {
    loadStatus()
  }, [loadStatus, adVersion])

  return (
    <>
      <div className="page-head">
        <div>
          <h1>Domain Management</h1>
          <p>
            Manage Active Directory users, groups, and domain settings
            {status?.configured && status?.dc_host ? ` · DC: ${status.dc_host}` : ''}
          </p>
        </div>
        <div className="page-actions">
          <span className={`badge ${canWrite ? 'badge-teal' : 'badge-blue'}`}>
            {canWrite ? 'Write' : 'Read'}
          </span>
        </div>
      </div>

      {!canWrite && (
        <div className="notice warn">
          <Icon name="info" />
          <span>Your access level for Domain Management is Read, so directory and group actions are view-only.</span>
        </div>
      )}

      {statusError && (
        <div className="notice err" role="alert">
          <Icon name="alert" />
          <span>{statusError}</span>
        </div>
      )}

      <div className="ad-tabs" role="tablist" aria-label="Domain Management sections">
        <button
          type="button"
          role="tab"
          aria-selected={tab === 'directory'}
          className={`ad-tab ${tab === 'directory' ? 'active' : ''}`}
          onClick={() => setTab('directory')}
        >
          <Icon name="users" /> Directory
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={tab === 'groups'}
          className={`ad-tab ${tab === 'groups' ? 'active' : ''}`}
          onClick={() => setTab('groups')}
        >
          <Icon name="layers" /> Groups
        </button>
        {isSuperadmin && (
          <button
            type="button"
            role="tab"
            aria-selected={tab === 'settings'}
            className={`ad-tab ${tab === 'settings' ? 'active' : ''}`}
            onClick={() => setTab('settings')}
          >
            <Icon name="settings" /> Settings
          </button>
        )}
      </div>

      {tab === 'directory' && (
        <DomainDirectoryTab
          status={status}
          canWrite={canWrite}
          isSuperadmin={isSuperadmin}
          onOpenSettings={() => setTab('settings')}
        />
      )}

      {tab === 'groups' && (
        <DomainGroupsTab
          status={status}
          canWrite={canWrite}
          isSuperadmin={isSuperadmin}
          onOpenSettings={() => setTab('settings')}
        />
      )}

      {tab === 'settings' && isSuperadmin && (
        <DomainSettingsTab
          onSaved={async () => {
            await loadStatus()
          }}
        />
      )}
    </>
  )
}
