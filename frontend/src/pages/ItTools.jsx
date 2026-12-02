import { Link } from 'react-router-dom'
import { useApp } from '../store/AppContext'
import Icon from '../components/Icon'
import Forbidden from './Forbidden'

const TOOL_DESCRIPTIONS = {
  domain_management: 'Manage Active Directory users, organizational units, security groups, and domain settings.',
}

export default function ItTools() {
  const { user, visibleMenus, can } = useApp()

  const parentMenu = visibleMenus.find((m) => m.code === 'it_tools')
  const childTools = parentMenu ? visibleMenus.filter((m) => m.parentId === parentMenu.id) : []

  const hasAccess = can('it_tools', 'read') || childTools.length > 0
  if (!hasAccess) return <Forbidden />

  return (
    <>
      <div className="page-head">
        <div>
          <h1>{parentMenu?.name || 'IT Tools'}</h1>
          <p>Central workspace hub for IT administration tools and utilities.</p>
        </div>
      </div>

      {childTools.length === 0 ? (
        <div className="card module-card">
          <span className="kpi-icon">
            <Icon name={parentMenu?.icon || 'wrench'} />
          </span>
          <h3 className="card-title">No IT Tools Available</h3>
          <p>
            No child tools are currently active or assigned to your account. Administrators can add tools under{' '}
            <strong>IT Tools</strong> in Menu Management.
          </p>
        </div>
      ) : (
        <div className="tools-grid">
          {childTools.map((tool) => {
            const isWrite = user?.isSuperadmin || can(tool.code, 'write')
            const desc = TOOL_DESCRIPTIONS[tool.code] || `Open the ${tool.name} workspace.`
            return (
              <Link key={tool.code} to={tool.path} className="card tool-card">
                <div className="tool-card-top">
                  <span className="kpi-icon">
                    <Icon name={tool.icon} />
                  </span>
                  <span className={`badge ${isWrite ? 'badge-teal' : 'badge-blue'}`}>
                    {isWrite ? 'Write' : 'Read'}
                  </span>
                </div>
                <div className="tool-card-body">
                  <h3>{tool.name}</h3>
                  <p>{desc}</p>
                </div>
                <div className="tool-card-foot">
                  <span>Open tool</span>
                  <Icon name="chevronRight" />
                </div>
              </Link>
            )
          })}
        </div>
      )}
    </>
  )
}
