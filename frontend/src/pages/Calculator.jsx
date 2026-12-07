import { useEffect, useState } from 'react'
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { Car, Coins, Factory, Home, Sigma, TreePine, Zap } from 'lucide-react'
import { api } from '../lib/api'
import { useApp, usePoll } from '../lib/store'
import { num } from '../lib/format'
import { AnimatedNumber, Card, DataBadge, inputCls } from '../components/ui'
import { ChartCard, useChartTheme } from '../components/charts'

const FIELDS = [
  ['boards', 1, 2000, 1], ['active_w', 50, 500, 5], ['sleep_w', 0, 150, 1], ['saved_hours_per_day', 0, 12, 0.25],
  ['school_days', 100, 250, 1], ['price_per_kwh', 0.5, 15, 0.1], ['co2_kg_per_kwh', 0.1, 1, 0.001], ['national_boards', 1000, 1000000, 1000],
]
const LABEL = { boards: 'calc.boards', active_w: 'calc.active', sleep_w: 'calc.sleep', saved_hours_per_day: 'calc.hours', school_days: 'calc.days',
  price_per_kwh: 'calc.price', co2_kg_per_kwh: 'calc.co2', national_boards: 'calc.national' }

// Same formula as the backend (energy.py) – used only to draw the scenario chart instantly.
const kwhOf = (v, hours) => v.boards * Math.max(v.active_w - v.sleep_w, 0) * hours * v.school_days / 1000

export default function Calculator() {
  const { t, lang } = useApp()
  const { data: settings } = usePoll('/api/settings')
  const [v, setV] = useState({ boards: 40, active_w: 200, sleep_w: 35, saved_hours_per_day: 3, school_days: 180, price_per_kwh: 4.5, co2_kg_per_kwh: 0.442, national_boards: 620000 })
  const [r, setR] = useState(null)
  const ct = useChartTheme()
  useEffect(() => {
    if (!settings) return
    const e = settings.energy
    setV((x) => ({ ...x, active_w: e.active_w, sleep_w: e.display_off_w, school_days: e.school_days_per_year, price_per_kwh: e.price_per_kwh,
      co2_kg_per_kwh: e.co2_kg_per_kwh, national_boards: e.national_board_count }))
  }, [settings])
  useEffect(() => {
    const id = setTimeout(() => api('/api/calculator', { method: 'POST', body: v }).then(setR).catch(() => {}), 250)
    return () => clearTimeout(id)
  }, [v])
  const big = (val, unit, d = 0) => <AnimatedNumber value={val} format={(x) => `${num(x, lang, d)} ${unit}`} />
  const scenario = [1, 2, 3, 4, 5, 6].map((h) => ({ hours: `${h} ${t('common.hours')}`, kwh: kwhOf(v, h) }))

  return (
    <div className="space-y-6">
      <div className="rounded-2xl bg-sky-50 p-3 text-sm text-sky-900 dark:bg-sky-500/10 dark:text-sky-200"><DataBadge label="estimate" /> {t('calc.disclaimer')}</div>
      <div className="grid gap-6 xl:grid-cols-[400px_1fr]">
        <Card title={t('calc.title')}>
          <div className="space-y-4">
            {FIELDS.map(([k, min, max, step]) => (
              <div key={k}>
                <div className="mb-1 flex items-center justify-between text-sm"><span className="font-medium">{t(LABEL[k])}</span>
                  <input type="number" className={`${inputCls} !w-32 !py-1.5 text-right`} value={v[k]} min={0} step={step}
                    onChange={(e) => setV({ ...v, [k]: Math.max(0, Number(e.target.value)) })} /></div>
                <input type="range" className="w-full accent-emerald-600" min={min} max={max} step={step} value={Math.min(Math.max(v[k], min), max)}
                  onChange={(e) => setV({ ...v, [k]: Number(e.target.value) })} aria-label={t(LABEL[k])} />
              </div>
            ))}
            <div className="rounded-xl bg-slate-50 p-3 text-xs text-slate-600 dark:bg-white/5 dark:text-slate-300"><Sigma size={12} className="mr-1 inline" />{t('calc.formula')}: kWh = {t('calc.boards').toLowerCase()} × (W<sub>aktif</sub> − W<sub>uyku</sub>) × {t('common.hours')} × gün / 1000</div>
          </div>
        </Card>
        {r && (
          <div className="space-y-6">
            <div className="grid gap-4 md:grid-cols-3">
              {['daily', 'monthly', 'annual'].map((p) => (
                <div key={p} className="card animate-rise">
                  <div className="text-sm font-semibold text-slate-500">{t(`calc.${p}`)}</div>
                  <div className="mt-2 flex items-center gap-2 text-2xl font-bold text-emerald-600 dark:text-emerald-400"><Zap size={20} />{big(r[p].kwh, 'kWh', 1)}</div>
                  <div className="mt-1 flex items-center gap-2 text-lg font-semibold text-amber-600"><Coins size={16} />{big(r[p].money, '₺', 0)}</div>
                  <div className="mt-1 flex items-center gap-2 text-sm text-slate-600 dark:text-slate-300"><Factory size={14} />{big(r[p].co2_kg, 'kg CO₂', 0)}</div>
                </div>
              ))}
            </div>
            <div className="relative overflow-hidden rounded-3xl bg-gradient-to-br from-navy-900 to-emerald-900 p-6 text-white">
              <div className="flex flex-wrap items-center gap-2 text-sm text-teal-200">{t('calc.nationwide')} · {num(v.national_boards, lang, 0)} <DataBadge label="estimate" /></div>
              <div className="mt-2 grid gap-4 md:grid-cols-3">
                <div><div className="text-4xl font-extrabold">{big(r.national_annual.kwh / 1e6, 'GWh', 2)}</div><div className="text-sm text-slate-300">{t('calc.energy')}</div></div>
                <div><div className="text-4xl font-extrabold">{big(r.national_annual.money / 1e6, 'M ₺', 1)}</div><div className="text-sm text-slate-300">{t('calc.money')}</div></div>
                <div><div className="text-4xl font-extrabold">{big(r.national_annual.co2_kg / 1000, 't CO₂', 0)}</div><div className="text-sm text-slate-300">{t('calc.co2Saved')}</div></div>
              </div>
              <div className="mt-5 grid gap-3 text-sm sm:grid-cols-3">
                <Eq icon={Home} v={r.national_annual.equivalents.households_year} label={t('calc.households')} lang={lang} />
                <Eq icon={TreePine} v={r.national_annual.equivalents.trees_year} label={t('calc.trees')} lang={lang} />
                <Eq icon={Car} v={r.national_annual.equivalents.car_km} label={t('calc.carKm')} lang={lang} />
              </div>
            </div>
            <ChartCard title={`${t('calc.compare')} · ${t('calc.annual')} (${num(v.boards, lang, 0)} ${t('calc.boards').toLowerCase()})`} badge={<DataBadge label="estimate" />}
              rows={scenario} columns={[{ key: 'hours', label: t('calc.hours') }, { key: 'kwh', label: 'kWh', fmt: (x) => num(x, lang, 0) }]}>
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={scenario} margin={{ left: 0, right: 8 }}>
                  <CartesianGrid vertical={false} stroke={ct.grid} />
                  <XAxis dataKey="hours" {...ct.axisProps} />
                  <YAxis {...ct.axisProps} width={70} tickFormatter={(x) => num(x, lang, 0)} />
                  <Tooltip {...ct.tooltip} formatter={(x) => `${num(x, lang, 0)} kWh`} />
                  <Bar dataKey="kwh" fill={ct.series[0]} radius={[4, 4, 0, 0]} maxBarSize={56} />
                </BarChart>
              </ResponsiveContainer>
            </ChartCard>
          </div>
        )}
      </div>
    </div>
  )
}

function Eq({ icon: Icon, v, label, lang }) {
  return <div className="flex items-center gap-3 rounded-2xl bg-white/10 p-3"><Icon className="text-emerald-300" /><div><div className="text-xl font-bold"><AnimatedNumber value={v} format={(x) => num(x, lang, 0)} /></div><div className="text-xs text-slate-300">{label}</div></div></div>
}
