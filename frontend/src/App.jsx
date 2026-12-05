import { Navigate, Outlet, Route, Routes, useLocation } from 'react-router-dom'
import { useApp } from './store/AppContext'
import Layout from './components/Layout'
import ToastHost from './components/ToastHost'
import Login from './pages/Login'
import ChangePassword from './pages/ChangePassword'
import ItTools from './pages/ItTools'
import Domain from './pages/Domain'
import Activity from './pages/Activity'
import DailyActivities from './pages/DailyActivities'
import AssetInventory from './pages/AssetInventory'
import InventoryMaster from './pages/InventoryMaster'
import InventoryBaseline from './pages/InventoryBaseline'
import InventoryAssets from './pages/InventoryAssets'
import InventoryIp from './pages/InventoryIp'
import ProjectDetail from './pages/ProjectDetail'
import Projects from './pages/Projects'
import Users from './pages/Users'
import Menus from './pages/Menus'
import ModulePage from './pages/ModulePage'
import Forbidden from './pages/Forbidden'

function SessionLoading() {
  return (
    <div className="auth-clean">
      <div className="card auth-box" style={{ textAlign: 'center' }}>
        <p className="card-sub">Restoring session...</p>
      </div>
    </div>
  )
}

// Require authentication. Force password change if `mustChangePassword` is true.
function RequireAuth() {
  const { user, authReady } = useApp()
  const location = useLocation()
  if (!authReady) return <SessionLoading />
  if (!user) return <Navigate to="/login" replace state={{ from: location }} />
  if (user.mustChangePassword && location.pathname !== '/change-password') {
    return <Navigate to="/change-password" replace />
  }
  return <Outlet />
}

// Per-menu UI guard. Backend enforces the actual security check.
function Guard({ menu, level = 'read', children }) {
  const { can } = useApp()
  return can(menu, level) ? children : <Forbidden />
}

// Redirect "/" to the first accessible menu for the current user.
function Home() {
  const { visibleMenus, can } = useApp()
  const firstAccessible =
    visibleMenus.find((m) => can(m.code, 'read')) ||
    visibleMenus.find((m) => m.parentId !== null) ||
    visibleMenus[0]
  if (!firstAccessible) return <Forbidden />
  return <Navigate to={firstAccessible.path} replace />
}

export default function App() {
  return (
    <>
      <Routes>
        <Route path="/login" element={<Login />} />
        <Route element={<RequireAuth />}>
          <Route path="/change-password" element={<ChangePassword />} />
          <Route element={<Layout />}>
            <Route index element={<Home />} />
            <Route path="/it-tools" element={<ItTools />} />
            <Route
              path="/it-tools/domain"
              element={
                <Guard menu="domain">
                  <Domain />
                </Guard>
              }
            />
            <Route path="/activity" element={<Activity />} />
            <Route
              path="/activity/daily"
              element={
                <Guard menu="daily_activities">
                  <DailyActivities />
                </Guard>
              }
            />
            <Route
              path="/activity/projects"
              element={
                <Guard menu="projects">
                  <Projects />
                </Guard>
              }
            />
            <Route
              path="/activity/projects/:projectId"
              element={
                <Guard menu="projects">
                  <ProjectDetail />
                </Guard>
              }
            />
            <Route path="/asset-inventory" element={<AssetInventory />} />
            <Route
              path="/asset-inventory/master-data"
              element={
                <Guard menu="inventory_master">
                  <InventoryMaster />
                </Guard>
              }
            />
            <Route
              path="/asset-inventory/baseline"
              element={
                <Guard menu="inventory_baseline">
                  <InventoryBaseline />
                </Guard>
              }
            />
            <Route
              path="/asset-inventory/assets"
              element={
                <Guard menu="inventory_assets">
                  <InventoryAssets />
                </Guard>
              }
            />
            <Route
              path="/asset-inventory/ip-usage"
              element={
                <Guard menu="inventory_ip">
                  <InventoryIp />
                </Guard>
              }
            />
            <Route
              path="/users"
              element={
                <Guard menu="users">
                  <Users />
                </Guard>
              }
            />
            <Route
              path="/menus"
              element={
                <Guard menu="menus">
                  <Menus />
                </Guard>
              }
            />
            <Route path="/*" element={<ModulePage />} />
          </Route>
        </Route>
      </Routes>
      <ToastHost />
    </>
  )
}
