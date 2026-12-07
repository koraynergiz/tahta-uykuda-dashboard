// Global app state: language, theme, data source (real/demo), logged-in user, notifications.
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from 'react'
import { api, getSession, setSession } from './api'
import { makeT } from './i18n'

const Ctx = createContext(null)
export const useApp = () => useContext(Ctx)

export function AppProvider({ children }) {
  const [lang, setLang] = useState(localStorage.getItem('tahta.lang') || 'tr')
  const [theme, setTheme] = useState(localStorage.getItem('tahta.theme') ||
    (window.matchMedia?.('(prefers-color-scheme: dark)').matches ? 'dark' : 'light'))
  const [user, setUser] = useState(getSession())
  const [meta, setMeta] = useState(null)
  const [source, setSourceState] = useState(localStorage.getItem('tahta.source') || '')
  const [toasts, setToasts] = useState([])
  const toastId = useRef(0)

  useEffect(() => { localStorage.setItem('tahta.lang', lang); document.documentElement.lang = lang }, [lang])
  useEffect(() => {
    localStorage.setItem('tahta.theme', theme)
    document.documentElement.classList.toggle('dark', theme === 'dark')
  }, [theme])
  useEffect(() => {
    api('/api/meta').then((m) => {
      setMeta(m)
      if (!localStorage.getItem('tahta.source')) setSourceState(m.default_source)
      if (!localStorage.getItem('tahta.lang')) setLang(m.language || 'tr')
    }).catch(() => setMeta({ demo_enabled: true, default_source: 'demo' }))
    const onLogout = () => setUser(null)
    window.addEventListener('tahta:logout', onLogout)
    return () => window.removeEventListener('tahta:logout', onLogout)
  }, [])

  const setSource = (s) => { localStorage.setItem('tahta.source', s); setSourceState(s) }
  const notify = useCallback((text, kind = 'ok') => {
    const id = ++toastId.current
    setToasts((ts) => [...ts, { id, text, kind }])
    setTimeout(() => setToasts((ts) => ts.filter((x) => x.id !== id)), 4500)
  }, [])
  const login = (s) => { setSession(s); setUser(s) }
  const logout = () => { setSession(null); setUser(null) }
  const t = useMemo(() => makeT(lang), [lang])
  const role = user?.role || 'viewer'
  const can = (needed) => ({ viewer: 1, teacher: 2, admin: 3 }[role] >= { viewer: 1, teacher: 2, admin: 3 }[needed])

  const value = { lang, setLang, theme, setTheme, user, login, logout, meta, source: source || meta?.default_source || 'demo',
    setSource, t, notify, toasts, can }
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>
}

// Fetch data and refresh it every `interval` ms. Re-fetches when `deps` change.
export function usePoll(path, interval = 0, deps = []) {
  const [data, setData] = useState(null)
  const [error, setError] = useState(null)
  const [loading, setLoading] = useState(true)
  const load = useCallback(async () => {
    if (!path) return
    try { setData(await api(path)); setError(null) } catch (e) { setError(e) } finally { setLoading(false) }
  }, [path])
  useEffect(() => {
    setLoading(true)
    load()
    if (!interval) return undefined
    const id = setInterval(load, interval)
    return () => clearInterval(id)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [load, interval, ...deps])
  return { data, error, loading, reload: load, setData }
}
