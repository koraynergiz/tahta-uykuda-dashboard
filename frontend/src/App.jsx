import { useEffect, useState } from 'react'
import Layout from './components/Layout'
import Login from './pages/Login'
import Dashboard from './pages/Dashboard'
import Boards from './pages/Boards'
import Schedule from './pages/Schedule'
import Demo from './pages/Demo'
import AIPanel from './pages/AIPanel'
import Environment from './pages/Environment'
import Calculator from './pages/Calculator'
import Reports from './pages/Reports'
import Settings from './pages/Settings'
import { useApp } from './lib/store'

export const PAGES = { dashboard: Dashboard, boards: Boards, schedule: Schedule, demo: Demo, ai: AIPanel,
  environment: Environment, calculator: Calculator, reports: Reports, settings: Settings }

// Tiny hash router: #/boards -> Boards page. Works offline and needs no server configuration.
function usePage() {
  const read = () => (window.location.hash.replace(/^#\/?/, '') || 'dashboard').split('?')[0]
  const [page, setPage] = useState(read())
  useEffect(() => {
    const on = () => setPage(read())
    window.addEventListener('hashchange', on)
    return () => window.removeEventListener('hashchange', on)
  }, [])
  return page
}

export default function App() {
  const { user } = useApp()
  const page = usePage()
  if (!user) return <Login />
  const Page = PAGES[page] || Dashboard
  return <Layout page={PAGES[page] ? page : 'dashboard'}><Page /></Layout>
}
