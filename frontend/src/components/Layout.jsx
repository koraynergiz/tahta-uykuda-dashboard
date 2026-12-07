import { useState } from 'react'
import { BarChart3, BrainCircuit, Calculator, CalendarDays, FileText, LayoutDashboard, Leaf, LogOut, Menu, MonitorSmartphone,
  PlayCircle, Settings, X } from 'lucide-react'
import { useApp } from '../lib/store'
import { Logo, Segmented, ThemeIcon } from './ui'

const NAV = [
  ['dashboard', LayoutDashboard], ['boards', MonitorSmartphone], ['schedule', CalendarDays], ['demo', PlayCircle],
  ['ai', BrainCircuit], ['environment', Leaf], ['calculator', Calculator], ['reports', FileText], ['settings', Settings],
]

export default function Layout({ page, children }) {
  const { t, lang, setLang, theme, setTheme, user, logout, source, setSource, meta, toasts } = useApp()
  const [open, setOpen] = useState(false)
  const nav = (
    <nav className="flex flex-col gap-1">
      {NAV.map(([key, Icon]) => (
        <a key={key} href={`#/${key}`} onClick={() => setOpen(false)}
          className={`flex min-h-[48px] items-center gap-3 rounded-2xl px-4 text-[15px] font-medium transition ${page === key
            ? 'bg-gradient-to-r from-emerald-500/20 to-teal-500/10 text-white ring-1 ring-emerald-400/30'
            : 'text-slate-300 hover:bg-white/5 hover:text-white'}`}>
          <Icon size={19} strokeWidth={1.8} />{t(`nav.${key}`)}
        </a>
      ))}
    </nav>
  )
  return (
    <div className="flex min-h-screen">
      <aside className={`fixed inset-y-0 left-0 z-40 w-72 transform bg-gradient-to-b from-navy-900 via-navy-900 to-navy-950 p-5 transition-transform lg:static lg:translate-x-0 ${open ? 'translate-x-0' : '-translate-x-full'}`}>
        <div className="mb-8 flex items-center gap-3">
          <Logo size={44} />
          <div>
            <div className="text-lg font-bold text-white">Tahta Uykuda</div>
            <div className="text-xs leading-tight text-teal-300">{t('slogan')}</div>
          </div>
          <button className="ml-auto text-slate-300 lg:hidden" onClick={() => setOpen(false)} aria-label="close menu"><X /></button>
        </div>
        {nav}
        <div className="mt-8 rounded-2xl bg-white/5 p-4 text-xs text-slate-400">
          <BarChart3 size={14} className="mb-1 inline text-emerald-400" /> v{meta?.version || '0.1.0'} · {user?.username} ({t(`set.roles.${user?.role}`)})
        </div>
      </aside>
      {open && <div className="fixed inset-0 z-30 bg-black/40 lg:hidden" onClick={() => setOpen(false)} />}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-20 flex flex-wrap items-center gap-3 border-b border-slate-200/70 bg-white/80 px-4 py-3 backdrop-blur dark:border-white/10 dark:bg-navy-950/80 lg:px-8">
          <button className="rounded-xl p-2 lg:hidden" onClick={() => setOpen(true)} aria-label="menu"><Menu /></button>
          <h1 className="text-xl font-bold tracking-tight">{t(`nav.${page}`)}</h1>
          <div className="ml-auto flex flex-wrap items-center gap-2">
            {meta?.demo_enabled && (
              <div className="flex items-center gap-2">
                <span className="hidden text-xs text-slate-500 sm:inline">{t('source.label')}</span>
                <Segmented value={source} onChange={setSource} options={[{ value: 'real', label: t('source.real') }, { value: 'demo', label: t('source.demo') }]} />
              </div>
            )}
            <Segmented value={lang} onChange={setLang} options={[{ value: 'tr', label: 'TR' }, { value: 'en', label: 'EN' }]} />
            <button className="rounded-xl p-2.5 hover:bg-slate-100 dark:hover:bg-white/10" onClick={() => setTheme(theme === 'dark' ? 'light' : 'dark')}
              aria-label={t('set.theme')}><ThemeIcon theme={theme} /></button>
            <button className="rounded-xl p-2.5 hover:bg-slate-100 dark:hover:bg-white/10" onClick={logout} aria-label={t('common.logout')} title={t('common.logout')}><LogOut size={18} /></button>
          </div>
        </header>
        {source === 'demo' && (
          <div className="bg-gradient-to-r from-violet-600 to-indigo-600 px-4 py-1.5 text-center text-xs font-medium text-white lg:px-8">
            {t('label.demo')} — {t('label.demoHint')}
          </div>
        )}
        <main className="mx-auto w-full max-w-[1600px] flex-1 p-4 lg:p-8">{children}</main>
      </div>
      <div className="fixed bottom-4 right-4 z-50 flex flex-col gap-2">
        {toasts.map((x) => (
          <div key={x.id} className={`animate-rise rounded-2xl px-4 py-3 text-sm font-medium text-white shadow-lg ${x.kind === 'error' ? 'bg-rose-600' : 'bg-navy-900 dark:bg-emerald-700'}`}>{x.text}</div>
        ))}
      </div>
    </div>
  )
}
