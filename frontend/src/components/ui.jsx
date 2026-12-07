// Reusable building blocks (cards, buttons, badges, forms, modal).
import { useEffect, useRef, useState } from 'react'
import { AlertTriangle, CheckCircle2, CircleDot, FlaskConical, Gauge, Moon, PowerOff, Sun, UserCheck, X } from 'lucide-react'
import { useApp } from '../lib/store'

export function Logo({ size = 40 }) {
  return <img src="/logo.svg" width={size} height={size} alt="Tahta Uykuda" className="shrink-0" />
}

export function Card({ title, subtitle, actions, children, className = '', badge }) {
  return (
    <section className={`card animate-rise ${className}`}>
      {(title || actions) && (
        <header className="mb-4 flex flex-wrap items-start justify-between gap-2">
          <div>
            <h2 className="flex items-center gap-2 text-base font-semibold text-slate-800 dark:text-slate-100">{title}{badge}</h2>
            {subtitle && <p className="mt-0.5 text-sm text-slate-500 dark:text-slate-400">{subtitle}</p>}
          </div>
          {actions && <div className="flex flex-wrap gap-2">{actions}</div>}
        </header>
      )}
      {children}
    </section>
  )
}

export function Button({ children, variant = 'primary', icon: Icon, className = '', size = 'md', ...props }) {
  const styles = {
    primary: 'bg-emerald-600 text-white hover:bg-emerald-700 shadow-sm shadow-emerald-600/20',
    navy: 'bg-navy-900 text-white hover:bg-navy-800 dark:bg-slate-100 dark:text-navy-900 dark:hover:bg-white',
    ghost: 'bg-transparent text-slate-700 hover:bg-slate-100 dark:text-slate-200 dark:hover:bg-white/10',
    outline: 'border border-slate-300 bg-white text-slate-700 hover:bg-slate-50 dark:border-white/15 dark:bg-transparent dark:text-slate-200 dark:hover:bg-white/5',
    danger: 'bg-rose-600 text-white hover:bg-rose-700',
    warn: 'bg-amber-500 text-white hover:bg-amber-600',
    teal: 'bg-teal-600 text-white hover:bg-teal-700',
  }
  const sizes = { sm: 'px-3 py-1.5 text-sm min-h-[36px]', md: 'px-4 py-2.5 text-sm min-h-[44px]', lg: 'px-5 py-3.5 text-base min-h-[56px]' }
  return (
    <button className={`inline-flex items-center justify-center gap-2 rounded-xl font-medium transition active:scale-[.98] disabled:cursor-not-allowed disabled:opacity-50 ${styles[variant]} ${sizes[size]} ${className}`} {...props}>
      {Icon && <Icon size={size === 'lg' ? 20 : 16} strokeWidth={2} />}{children}
    </button>
  )
}

// Data label: measured / estimated / demo / estimate. Always shown next to numbers.
export function DataBadge({ label }) {
  const { t } = useApp()
  if (!label) return null
  const cfg = {
    measured: ['bg-emerald-50 text-emerald-800 ring-emerald-600/30 dark:bg-emerald-500/10 dark:text-emerald-300', Gauge],
    estimated: ['bg-sky-50 text-sky-800 ring-sky-600/30 dark:bg-sky-500/10 dark:text-sky-300', CircleDot],
    estimate: ['bg-sky-50 text-sky-800 ring-sky-600/30 dark:bg-sky-500/10 dark:text-sky-300', CircleDot],
    demo: ['bg-violet-50 text-violet-800 ring-violet-600/30 dark:bg-violet-500/10 dark:text-violet-300', FlaskConical],
  }[label] || ['bg-slate-100 text-slate-700 ring-slate-500/30', CircleDot]
  const Icon = cfg[1]
  return (
    <span title={t(`label.${label}Hint`)} className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[11px] font-semibold uppercase tracking-wide ring-1 ring-inset ${cfg[0]}`}>
      <Icon size={11} />{t(`label.${label}`)}
    </span>
  )
}

// Board status: colour + icon + text (never colour alone).
export const STATUS = {
  active: { color: '#16a34a', bg: 'bg-green-500', ring: 'ring-green-500/30', text: 'text-green-700 dark:text-green-400', Icon: CheckCircle2 },
  countdown: { color: '#16a34a', bg: 'bg-green-500', ring: 'ring-green-500/30', text: 'text-green-700 dark:text-green-400', Icon: CheckCircle2 },
  sleep: { color: '#2563eb', bg: 'bg-blue-600', ring: 'ring-blue-500/30', text: 'text-blue-700 dark:text-blue-400', Icon: Moon },
  override: { color: '#ea580c', bg: 'bg-orange-500', ring: 'ring-orange-500/30', text: 'text-orange-700 dark:text-orange-400', Icon: UserCheck },
  offline: { color: '#6b7280', bg: 'bg-gray-400', ring: 'ring-gray-400/30', text: 'text-gray-600 dark:text-gray-400', Icon: PowerOff },
  error: { color: '#dc2626', bg: 'bg-red-600', ring: 'ring-red-500/30', text: 'text-red-700 dark:text-red-400', Icon: AlertTriangle },
}

export function StatusPill({ status }) {
  const { t } = useApp()
  const s = STATUS[status] || STATUS.offline
  return (
    <span className={`inline-flex items-center gap-1.5 rounded-full bg-white px-2.5 py-1 text-xs font-semibold ring-1 dark:bg-white/5 ${s.ring} ${s.text}`}>
      <s.Icon size={13} />{t(`status.${status}`)}
    </span>
  )
}

export function Field({ label, children, hint }) {
  return (
    <label className="block text-sm">
      <span className="mb-1 block font-medium text-slate-700 dark:text-slate-300">{label}</span>
      {children}
      {hint && <span className="mt-1 block text-xs text-slate-500">{hint}</span>}
    </label>
  )
}

export const inputCls = 'w-full rounded-xl border border-slate-300 bg-white px-3 py-2.5 text-sm text-slate-900 outline-none transition focus:border-emerald-500 focus:ring-2 focus:ring-emerald-500/20 dark:border-white/15 dark:bg-navy-900 dark:text-slate-100'

export function Input(props) { return <input className={inputCls} {...props} /> }
export function Select({ children, ...props }) { return <select className={inputCls} {...props}>{children}</select> }

export function Modal({ open, onClose, title, children, wide = false }) {
  useEffect(() => {
    if (!open) return undefined
    const onKey = (e) => e.key === 'Escape' && onClose()
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [open, onClose])
  if (!open) return null
  return (
    <div className="fixed inset-0 z-50 flex items-end justify-center bg-navy-950/60 p-0 backdrop-blur-sm sm:items-center sm:p-4" onClick={onClose}>
      <div role="dialog" aria-modal="true" className={`max-h-[92vh] w-full overflow-y-auto rounded-t-3xl bg-white p-6 shadow-2xl animate-rise dark:bg-navy-900 sm:rounded-3xl ${wide ? 'max-w-4xl' : 'max-w-lg'}`} onClick={(e) => e.stopPropagation()}>
        <div className="mb-4 flex items-center justify-between">
          <h3 className="text-lg font-semibold">{title}</h3>
          <button onClick={onClose} className="rounded-full p-2 hover:bg-slate-100 dark:hover:bg-white/10" aria-label="close"><X size={18} /></button>
        </div>
        {children}
      </div>
    </div>
  )
}

// Number that counts up smoothly when it changes.
export function AnimatedNumber({ value, format = (v) => v }) {
  const [shown, setShown] = useState(value || 0)
  const from = useRef(value || 0)
  useEffect(() => {
    if (value === null || value === undefined || Number.isNaN(value)) return undefined
    const start = performance.now(), a = from.current, b = value
    let raf
    const step = (now) => {
      const k = Math.min(1, (now - start) / 700)
      const eased = 1 - Math.pow(1 - k, 3)
      setShown(a + (b - a) * eased)
      if (k < 1) raf = requestAnimationFrame(step); else from.current = b
    }
    raf = requestAnimationFrame(step)
    return () => cancelAnimationFrame(raf)
  }, [value])
  if (value === null || value === undefined) return <>—</>
  return <>{format(shown)}</>
}

export function Stat({ icon: Icon, label, value, sub, tone = 'emerald', badge }) {
  const tones = {
    emerald: 'from-emerald-500/15 text-emerald-600 dark:text-emerald-400',
    teal: 'from-teal-500/15 text-teal-600 dark:text-teal-400',
    navy: 'from-indigo-500/15 text-indigo-600 dark:text-indigo-300',
    amber: 'from-amber-500/15 text-amber-600 dark:text-amber-400',
    blue: 'from-blue-500/15 text-blue-600 dark:text-blue-400',
  }
  return (
    <div className="card relative overflow-hidden animate-rise">
      <div className={`pointer-events-none absolute -right-6 -top-6 h-24 w-24 rounded-full bg-gradient-to-br to-transparent ${tones[tone]}`} />
      <div className="flex items-center justify-between">
        <span className={`rounded-xl bg-slate-50 p-2 dark:bg-white/5 ${tones[tone].split(' ').slice(1).join(' ')}`}>{Icon && <Icon size={20} />}</span>
        {badge}
      </div>
      <div className="mt-3 text-2xl font-bold tracking-tight text-slate-900 dark:text-white">{value}</div>
      <div className="text-sm font-medium text-slate-600 dark:text-slate-300">{label}</div>
      {sub && <div className="mt-1 text-xs text-slate-500 dark:text-slate-400">{sub}</div>}
    </div>
  )
}

export function Empty({ children }) {
  return <div className="rounded-2xl border border-dashed border-slate-300 p-8 text-center text-sm text-slate-500 dark:border-white/15">{children}</div>
}

export function Segmented({ value, onChange, options }) {
  return (
    <div className="inline-flex rounded-xl bg-slate-100 p-1 dark:bg-white/5">
      {options.map((o) => (
        <button key={o.value} onClick={() => onChange(o.value)}
          className={`min-h-[36px] rounded-lg px-3 text-sm font-medium transition ${value === o.value ? 'bg-white text-slate-900 shadow dark:bg-navy-800 dark:text-white' : 'text-slate-600 hover:text-slate-900 dark:text-slate-400 dark:hover:text-white'}`}>
          {o.label}
        </button>
      ))}
    </div>
  )
}

export function ThemeIcon({ theme }) { return theme === 'dark' ? <Sun size={18} /> : <Moon size={18} /> }

export function ErrorBox({ error }) {
  if (!error) return null
  return <div className="rounded-xl bg-rose-50 p-3 text-sm text-rose-700 dark:bg-rose-500/10 dark:text-rose-300">{String(error.message || error)}</div>
}

// Read a file chosen by the user as text (for CSV imports).
export function FilePick({ onText, label, accept = '.csv,text/csv' }) {
  const ref = useRef()
  return (
    <>
      <input ref={ref} type="file" accept={accept} className="hidden" onChange={async (e) => {
        const f = e.target.files?.[0]; if (f) onText(await f.text()); e.target.value = ''
      }} />
      <Button variant="outline" onClick={() => ref.current.click()}>{label}</Button>
    </>
  )
}
