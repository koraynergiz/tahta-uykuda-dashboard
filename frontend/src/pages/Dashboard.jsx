import { useState } from 'react'
import { Area, AreaChart, Bar, BarChart, CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { BrainCircuit, CalendarClock, Clock, Coins, Leaf, Monitor, MonitorCheck, Moon, Zap, ZapOff } from 'lucide-react'
import { useApp, usePoll } from '../lib/store'
import { dateTime, num, pct, shortDate, time } from '../lib/format'
import { AnimatedNumber, DataBadge, ErrorBox, Segmented, Stat } from '../components/ui'
import { ChartCard, Legend, useChartTheme } from '../components/charts'

export default function Dashboard() {
  const { t, lang, source } = useApp()
  const every = source === 'demo' ? 3000 : 15000
  const { data: s, error } = usePoll(`/api/dashboard/summary?source=${source}`, every, [source])
  const { data: c } = usePoll(`/api/dashboard/charts?source=${source}`, every * 2, [source])
  const ct = useChartTheme()
  const [range, setRange] = useState('daily')
  if (error) return <ErrorBox error={error} />
  if (!s) return <div className="text-slate-500">{t('common.loading')}</div>
  const label = s.data_label
  const badge = <DataBadge label={label} />
  const kwh = (v) => `${num(v, lang, 2)} kWh`
  const cur = s.currency === 'TL' ? '₺' : s.currency

  return (
    <div className="space-y-6">
      <div className="kpi-grid">
        <Stat icon={Monitor} tone="navy" label={t('dash.boards')} value={<AnimatedNumber value={s.boards.total} format={(v) => Math.round(v)} />}
          sub={`${s.boards.offline} ${t('status.offline').toLowerCase()} · ${s.boards.error} ${t('status.error').toLowerCase()}`} />
        <Stat icon={MonitorCheck} tone="emerald" label={t('dash.active')} value={<AnimatedNumber value={s.boards.active} format={(v) => Math.round(v)} />}
          sub={`${s.boards.override} ${t('status.override').toLowerCase()}`} />
        <Stat icon={Moon} tone="blue" label={t('dash.sleeping')} value={<AnimatedNumber value={s.boards.sleep} format={(v) => Math.round(v)} />} />
        <Stat icon={Zap} tone="emerald" label={t('dash.today')} badge={badge} value={<AnimatedNumber value={s.today.kwh} format={kwh} />}
          sub={`${s.today.sleeps} ${t('dash.sleepsToday')} · ${s.today.wrong_sleeps} ${t('dash.wrongToday')}`} />
        <Stat icon={ZapOff} tone="teal" label={t('dash.month')} badge={badge} value={<AnimatedNumber value={s.month.kwh} format={kwh} />} />
        <Stat icon={Coins} tone="amber" label={t('dash.money')} badge={badge} value={<AnimatedNumber value={s.month.money} format={(v) => `${num(v, lang, 2)} ${cur}`} />} />
        <Stat icon={Leaf} tone="emerald" label={t('dash.co2')} badge={badge} value={<AnimatedNumber value={s.month.co2_kg} format={(v) => `${num(v, lang, 2)} kg`} />} />
        <Stat icon={Clock} tone="blue" label={t('dash.duration')} value={<AnimatedNumber value={s.total.hours} format={(v) => `${num(v, lang, 1)} ${t('common.hours')}`} />}
          sub={`${kwh(s.total.kwh)}`} />
        <Stat icon={BrainCircuit} tone="navy" label={t('dash.ai')}
          value={s.ai.model_active ? pct(s.ai.safe_recall, lang) : '—'}
          sub={s.ai.model_active ? `${t('dash.safeRecall')} · ${t('dash.liveCorrect')}: ${pct(s.ai.live_correct_rate, lang)}` : t('dash.noModel')} />
        <Stat icon={CalendarClock} tone="teal" label={t('dash.next')} value={s.next_lesson ? time(s.next_lesson, lang) : '—'}
          sub={s.next_lesson ? dateTime(s.next_lesson, lang) : ''} />
      </div>

      {c && (
        <div className="grid gap-6 xl:grid-cols-2">
          <ChartCard title={t('dash.hourly')} badge={badge} rows={c.hourly}
            columns={[{ key: 'hour', label: 'Saat' }, { key: 'consumption_kwh', label: t('dash.withSystem') }, { key: 'without_system_kwh', label: t('dash.without') }]}>
            <Legend items={[{ label: t('dash.withSystem'), color: ct.series[0] }, { label: t('dash.without'), color: ct.neutral }]} />
            <ResponsiveContainer width="100%" height="88%">
              <AreaChart data={c.hourly} margin={{ left: -10, right: 8 }}>
                <defs><linearGradient id="gWith" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor={ct.series[0]} stopOpacity={0.35} /><stop offset="1" stopColor={ct.series[0]} stopOpacity={0} /></linearGradient></defs>
                <CartesianGrid vertical={false} stroke={ct.grid} />
                <XAxis dataKey="hour" {...ct.axisProps} />
                <YAxis {...ct.axisProps} unit=" kWh" width={70} />
                <Tooltip {...ct.tooltip} formatter={(v) => `${num(v, lang, 3)} kWh`} />
                <Area type="monotone" dataKey="without_system_kwh" name={t('dash.without')} stroke={ct.neutral} strokeDasharray="5 4" strokeWidth={2} fill="none" />
                <Area type="monotone" dataKey="consumption_kwh" name={t('dash.withSystem')} stroke={ct.series[0]} strokeWidth={2} fill="url(#gWith)" activeDot={{ r: 5, stroke: ct.surface, strokeWidth: 2 }} />
              </AreaChart>
            </ResponsiveContainer>
          </ChartCard>

          <ChartCard title={t(`dash.${range}`)} badge={badge}
            actions={<Segmented value={range} onChange={setRange} options={[{ value: 'daily', label: t('rep.day') }, { value: 'weekly', label: t('rep.week') }, { value: 'monthly', label: t('rep.month') }]} />}
            rows={c[range]} columns={[{ key: range === 'daily' ? 'date' : range === 'weekly' ? 'week' : 'month', label: t('dash.period') }, { key: 'kwh', label: 'kWh', fmt: (v) => num(v, lang, 2) }]}>
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={c[range]} margin={{ left: -10, right: 8 }} barCategoryGap={2}>
                <CartesianGrid vertical={false} stroke={ct.grid} />
                <XAxis dataKey={range === 'daily' ? 'date' : range === 'weekly' ? 'week' : 'month'} {...ct.axisProps}
                  tickFormatter={(v) => (range === 'monthly' ? v : shortDate(v, lang))} minTickGap={16} />
                <YAxis {...ct.axisProps} unit=" kWh" width={70} />
                <Tooltip {...ct.tooltip} formatter={(v) => [`${num(v, lang, 2)} kWh`, t('rep.saved')]} />
                <Bar dataKey="kwh" fill={ct.series[0]} radius={[4, 4, 0, 0]} maxBarSize={28} />
              </BarChart>
            </ResponsiveContainer>
          </ChartCard>

          <ChartCard title={t('dash.activeVsSleep')} badge={badge} rows={c.active_vs_sleep}
            columns={[{ key: 'time', label: 'Saat' }, { key: 'active', label: t('status.active') }, { key: 'sleeping', label: t('status.sleep') }]}>
            <Legend items={[{ label: t('status.active'), color: ct.series[0] }, { label: t('status.sleep'), color: ct.series[1] }]} />
            <ResponsiveContainer width="100%" height="88%">
              <AreaChart data={c.active_vs_sleep} margin={{ left: -20, right: 8 }}>
                <CartesianGrid vertical={false} stroke={ct.grid} />
                <XAxis dataKey="time" {...ct.axisProps} minTickGap={20} />
                <YAxis {...ct.axisProps} allowDecimals={false} />
                <Tooltip {...ct.tooltip} />
                <Area type="stepAfter" stackId="1" dataKey="active" name={t('status.active')} stroke={ct.surface} strokeWidth={2} fill={ct.series[0]} fillOpacity={0.85} />
                <Area type="stepAfter" stackId="1" dataKey="sleeping" name={t('status.sleep')} stroke={ct.surface} strokeWidth={2} fill={ct.series[1]} fillOpacity={0.85} />
              </AreaChart>
            </ResponsiveContainer>
          </ChartCard>

          <ChartCard title={t('dash.beforeAfter')} badge={<DataBadge label={c.before_after.label} />} rows={c.before_after.rows}
            columns={[{ key: 'phase', label: t('rep.phase') }, { key: c.before_after.label === 'measured' ? 'avg_kwh' : 'kwh', label: 'kWh', fmt: (v) => num(v, lang, 2) }]}>
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={c.before_after.rows.map((r) => ({ name: t(`dash.${r.phase}`), kwh: r.kwh ?? r.avg_kwh }))} margin={{ left: -10, right: 8 }} barCategoryGap="35%">
                <CartesianGrid vertical={false} stroke={ct.grid} />
                <XAxis dataKey="name" {...ct.axisProps} />
                <YAxis {...ct.axisProps} unit=" kWh" width={70} />
                <Tooltip {...ct.tooltip} formatter={(v) => `${num(v, lang, 2)} kWh`} />
                <Bar dataKey="kwh" fill={ct.series[3]} radius={[4, 4, 0, 0]} maxBarSize={80} label={{ position: 'top', fill: ct.axis, fontSize: 12, formatter: (v) => num(v, lang, 1) }} />
              </BarChart>
            </ResponsiveContainer>
          </ChartCard>

          <ChartCard title={t('dash.moneyOverTime')} badge={badge} rows={c.money_cumulative}
            columns={[{ key: 'date', label: t('rep.date') }, { key: 'money', label: cur, fmt: (v) => num(v, lang, 2) }]}>
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={c.money_cumulative} margin={{ left: -10, right: 8 }}>
                <defs><linearGradient id="gMoney" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor={ct.series[2]} stopOpacity={0.3} /><stop offset="1" stopColor={ct.series[2]} stopOpacity={0} /></linearGradient></defs>
                <CartesianGrid vertical={false} stroke={ct.grid} />
                <XAxis dataKey="date" {...ct.axisProps} tickFormatter={(v) => shortDate(v, lang)} minTickGap={20} />
                <YAxis {...ct.axisProps} width={60} />
                <Tooltip {...ct.tooltip} formatter={(v) => `${num(v, lang, 2)} ${cur}`} labelFormatter={(v) => shortDate(v, lang)} />
                <Area type="monotone" dataKey="money" name={t('dash.money')} stroke={ct.series[2]} strokeWidth={2} fill="url(#gMoney)" />
              </AreaChart>
            </ResponsiveContainer>
          </ChartCard>

          <ChartCard title={t('dash.aiOverTime')} badge={badge} rows={c.ai_live}
            columns={[{ key: 'date', label: t('rep.date') }, { key: 'correct_rate', label: t('dash.liveCorrect'), fmt: (v) => pct(v, lang) }]}>
            {c.ai_live.length ? <>
              <Legend items={[{ label: t('dash.liveCorrect'), color: ct.series[1] }]} />
              <ResponsiveContainer width="100%" height="88%">
                <LineChart data={c.ai_live} margin={{ left: -10, right: 8 }}>
                  <CartesianGrid vertical={false} stroke={ct.grid} />
                  <XAxis dataKey="date" {...ct.axisProps} tickFormatter={(v) => shortDate(v, lang)} minTickGap={20} />
                  <YAxis {...ct.axisProps} domain={[0, 1]} tickFormatter={(v) => pct(v, lang, 0)} width={50} />
                  <Tooltip {...ct.tooltip} formatter={(v) => pct(v, lang)} labelFormatter={(v) => shortDate(v, lang)} />
                  <Line type="monotone" dataKey="correct_rate" name={t('dash.liveCorrect')} stroke={ct.series[1]} strokeWidth={2} dot={{ r: 4, stroke: ct.surface, strokeWidth: 2 }} />
                </LineChart>
              </ResponsiveContainer>
            </> : <div className="flex h-full items-center justify-center text-sm text-slate-500">{t('ai.noMetrics')}</div>}
          </ChartCard>
        </div>
      )}
    </div>
  )
}
