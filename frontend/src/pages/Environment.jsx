import { Car, Factory, Home, Leaf, Target, TreePine, Zap } from 'lucide-react'
import { useApp, usePoll } from '../lib/store'
import { num, pct } from '../lib/format'
import { AnimatedNumber, Card, DataBadge, ErrorBox, Stat } from '../components/ui'

export default function Environment() {
  const { t, lang, source } = useApp()
  const { data: e, error } = usePoll(`/api/environment?source=${source}`, source === 'demo' ? 4000 : 30000, [source])
  if (error) return <ErrorBox error={error} />
  if (!e) return <div className="text-slate-500">{t('common.loading')}</div>
  const badge = <DataBadge label={e.data_label} />
  const progress = Math.min(1, e.school_year.progress || 0)
  const trees = Math.min(60, Math.round(e.total.trees_year))
  return (
    <div className="space-y-6">
      <div className="kpi-grid">
        <Stat icon={Zap} label={t('env.total')} badge={badge} value={<AnimatedNumber value={e.total.kwh} format={(v) => `${num(v, lang, 1)} kWh`} />} />
        <Stat icon={Factory} tone="teal" label={t('env.co2')} badge={badge} value={<AnimatedNumber value={e.total.co2_kg} format={(v) => `${num(v, lang, 1)} kg`} />} />
        <Stat icon={Home} tone="navy" label={t('env.households')} badge={badge} value={<AnimatedNumber value={e.total.households_year} format={(v) => num(v, lang, 2)} />} />
        <Stat icon={TreePine} tone="emerald" label={t('env.trees')} badge={badge} value={<AnimatedNumber value={e.total.trees_year} format={(v) => num(v, lang, 1)} />} />
        <Stat icon={Car} tone="amber" label={t('env.car')} badge={badge} value={<AnimatedNumber value={e.total.car_km} format={(v) => `${num(v, lang, 0)} km`} />} />
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        <Card title={t('env.goal')} badge={badge} subtitle={`${num(e.school_year.kwh, lang, 1)} / ${num(e.school_year.goal_kwh, lang, 0)} kWh`}>
          <div className="flex items-center gap-6">
            <svg viewBox="0 0 120 120" className="h-40 w-40 -rotate-90" role="img" aria-label={`${t('env.progress')} ${pct(progress, lang)}`}>
              <circle cx="60" cy="60" r="50" fill="none" stroke="currentColor" className="text-slate-100 dark:text-white/10" strokeWidth="12" />
              <circle cx="60" cy="60" r="50" fill="none" stroke="#059669" strokeWidth="12" strokeLinecap="round" strokeDasharray={`${progress * 314} 314`}
                style={{ transition: 'stroke-dasharray 1s ease' }} />
            </svg>
            <div>
              <div className="text-4xl font-extrabold text-emerald-600 dark:text-emerald-400">{pct(progress, lang, 0)}</div>
              <div className="flex items-center gap-1 text-sm text-slate-500"><Target size={14} />{t('env.progress')}</div>
              <div className="mt-3 text-sm">{t('env.avgHours')}: <b>{num(e.per_board.avg_saved_hours_per_day, lang, 2)} {t('common.hours')}</b></div>
            </div>
          </div>
        </Card>
        <Card title={t('env.trees')} badge={badge} subtitle={`${num(e.total.trees_year, lang, 1)} 🌳`}>
          <div className="flex flex-wrap gap-1.5" aria-hidden>
            {Array.from({ length: Math.max(trees, 1) }, (_, i) => (
              <TreePine key={i} size={26} className={`animate-rise ${i < trees ? 'text-emerald-600 dark:text-emerald-400' : 'text-slate-300'}`} style={{ animationDelay: `${i * 40}ms` }} />
            ))}
          </div>
          {e.total.trees_year > 60 && <p className="mt-2 text-xs text-slate-500">+{num(e.total.trees_year - 60, lang, 0)}</p>}
        </Card>
      </div>

      <div className="relative overflow-hidden rounded-[2rem] bg-gradient-to-br from-emerald-800 via-teal-800 to-navy-900 p-8 text-white">
        <Leaf className="pointer-events-none absolute -right-6 -top-6 text-white/10" size={200} />
        <div className="flex flex-wrap items-center gap-2 text-sm text-teal-100">{t('env.national')} · {num(e.national.boards, lang, 0)} <DataBadge label="estimate" /></div>
        <p className="mt-1 max-w-2xl text-sm text-teal-100/80">{t('env.nationalHint')} ({num(e.national.based_on_avg_hours, lang, 2)} {t('common.hours')}/gün)</p>
        <div className="mt-4 grid gap-6 sm:grid-cols-4">
          <Big v={e.national.kwh / 1e6} unit="GWh" label={t('calc.energy')} lang={lang} />
          <Big v={e.national.co2_kg / 1000} unit="t CO₂" label={t('calc.co2Saved')} lang={lang} d={0} />
          <Big v={e.national.money / 1e6} unit="M ₺" label={t('calc.money')} lang={lang} />
          <Big v={e.national.equivalents.households_year} unit="" label={t('calc.households')} lang={lang} d={0} />
        </div>
      </div>

      <Card title={t('env.factors')}>
        <dl className="grid gap-3 md:grid-cols-2">
          {Object.entries(e.factors).map(([k, v]) => (
            <div key={k} className="rounded-2xl bg-slate-50 p-3 text-sm dark:bg-white/5">
              <dt className="font-mono text-xs text-slate-500">{k} = <b className="text-slate-900 dark:text-white">{v}</b></dt>
              <dd className="mt-1 text-slate-600 dark:text-slate-300">{e.factor_sources[k]?.[lang]}</dd>
            </div>
          ))}
        </dl>
      </Card>
    </div>
  )
}

function Big({ v, unit, label, lang, d = 2 }) {
  return <div><div className="text-3xl font-extrabold"><AnimatedNumber value={v} format={(x) => `${num(x, lang, d)} ${unit}`} /></div><div className="text-sm text-teal-100/80">{label}</div></div>
}
