import { Link } from 'react-router-dom'
import { useApp } from '../store/AppContext'
import Icon from './Icon'
import Forbidden from '../pages/Forbidden'

// Landing page of a parent menu: shows the child menus the user may open as cards.
// Used by IT Tools and Activity.
export default function ModuleHub({ parentCode, fallbackTitle, fallbackIcon, intro, descriptions = {}, emptyHint }) {
  const { user, visibleMenus, can } = useApp()

  const parentMenu = visibleMenus.find((m) => m.code === parentCode)
  const children = parentMenu ? visibleMenus.filter((m) => m.parentId === parentMenu.id) : []

  if (!(can(parentCode, 'read') || children.length > 0)) return <Forbidden />

  return (
    <>
      <div className="page-head">
        <div>
          <h1>{parentMenu?.name || fallbackTitle}</h1>
          <p>{intro}</p>
        </div>
      </div>

      {children.length === 0 ? (
        <div className="card module-card">
          <span className="kpi-icon">
            <Icon name={parentMenu?.icon || fallbackIcon} />
          </span>
          <h3 className="card-title">Nothing Available</h3>
          <p>{emptyHint}</p>
        </div>
      ) : (
        <div className="tools-grid">
          {children.map((child) => {
            const isWrite = user?.isSuperadmin || can(child.code, 'write')
            return (
              <Link key={child.code} to={child.path} className="card tool-card">
                <div className="tool-card-top">
                  <span className="kpi-icon">
                    <Icon name={child.icon} />
                  </span>
                  <span className={`badge ${isWrite ? 'badge-teal' : 'badge-blue'}`}>{isWrite ? 'Write' : 'Read'}</span>
                </div>
                <div className="tool-card-body">
                  <h3>{child.name}</h3>
                  <p>{descriptions[child.code] || `Open ${child.name}.`}</p>
                </div>
                <div className="tool-card-foot">
                  <span>Open</span>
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
