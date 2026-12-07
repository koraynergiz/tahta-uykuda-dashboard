import { useState } from 'react'
import { Area, AreaChart, Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { BrainCircuit, CheckCircle2, Database, GraduationCap, Hand, Loader2, ShieldAlert, Timer } from 'lucide-react'
import { api } from '../lib/api'
import { useApp, usePoll } from '../lib/store'
import { dateTime, num, pct, WD_SHORT } from '../lib/format'
import { Button, Card, DataBadge, ErrorBox, Select, Stat } from '../components/ui'
import { ChartCard, useChartTheme } from '../components/charts'

// Sequential (single hue, light -> dark) for the heatmap; anchors flip in dark mode.
function seq(v, dark) {
  const a = dark ? [14, 37, 71] : [236, 253, 245], b = dark ? [52, 211, 153] : [4, 120, 87]
  const k = Math.max(0, Math.min(1, v))
  return `rgb(${a.map((x, i) => Math.round(x + (b[i] - x) * k)).join(',')})`
}

export default function AIPanel() {
  const { t, lang, source, can, notify, theme } = useApp()
  const { data: o, error, reload } = usePoll(`/api/ai/overview?source=${source}`, 0, [source])
  const { data: heat } = usePoll(`/api/ai/heatmap?source=${source}`, 0, [source])
  const { data: decisions } = usePoll(`/api/ai/decisions?source=${source}&limit=40`, source === 'demo' ? 5000 : 30000, [source])
  const { data: boards } = usePoll(`/api/boards?source=${source}`, 0, [source])
  const [boardId, setBoardId] = useState('')
  const bid = boardId || boards?.boards?.[0]?.id || ''
  const { data: profile } = usePoll(bid ? `/api/ai/profile?source=${source}&board_id=${bid}` : null, 0, [bid, source])
  const [training, setTraining] = useState(false)
  const ct = useChartTheme()
  if (error) return <ErrorBox error={error} />
  if (!o) return <div className="text-slate-500">{t('common.loading')}</div>
  const badge = <DataBadge label={o.data_label} />
  const m = (o.active || o.latest)?.metrics
  const train = async () => {
    setTraining(true)
    try { const r = await api(`/api/ai/train?source=${source}`, { method: 'POST' }); notify(`${t(`ai.statuses.${r.status}`, r.status)}`); reload() }
    catch (e) { notify(e.message, 'error') } finally { setTraining(false) }
  }
  const hours = Array.from({ length: 11 }, (_, i) => i + 7)
  const cell = (wd, h) => heat?.cells.find((c) => c.weekday === wd && c.hour === h)
  const cmp = o.comparison

  return (
    <div className="space-y-6">
      <div className="kpi-grid">
        <Stat icon={BrainCircuit} tone="navy" label={t('ai.status')} value={<span className="text-lg">{t(`ai.statuses.${o.status}`, o.status)}</span>} badge={badge}
          sub={o.active ? dateTime(o.active.trained_at, lang) : `${t('ai.requirements')}: ≥${o.requirements.min_samples} / ≥${o.requirements.min_days} ${t('ai.days').toLowerCase()}`} />
        <Stat icon={Database} label={t('ai.samples')} value={num(o.samples, lang, 0)} sub={`${o.days} ${t('ai.days').toLowerCase()}`} />
        <Stat icon={CheckCircle2} tone="emerald" label={t('ai.successful')} value={num(o.decisions.successful, lang, 0)} sub={`/ ${o.decisions.sleeps}`} />
        <Stat icon={ShieldAlert} tone="amber" label={t('ai.interrupted')} value={num(o.decisions.interrupted, lang, 0)} sub={`${t('ai.reports')}: ${o.decisions.teacher_reports}`} />
        <Stat icon={Hand} tone="blue" label={t('ai.overrides')} value={num(o.decisions.teacher_overrides, lang, 0)} />
      </div>

      <Card title={t('ai.metrics')} badge={badge} actions={can('admin') && <Button icon={training ? Loader2 : GraduationCap} disabled={training} onClick={train}>{t('ai.train')}</Button>}>
        {m ? (
          <>
            <div className="grid grid-cols-2 gap-3 md:grid-cols-4 xl:grid-cols-7">
              {[['safe_recall', 'safeRecall'], ['accuracy', 'accuracy'], ['precision', 'precision'], ['recall', 'recall'], ['f1', 'f1'], ['roc_auc', 'auc'], ['brier', 'brier']].map(([k, l]) => (
                <div key={k} className={`rounded-2xl p-3 ${k === 'safe_recall' ? 'bg-emerald-50 ring-1 ring-emerald-500/30 dark:bg-emerald-500/10' : 'bg-slate-50 dark:bg-white/5'}`}>
                  <div className="text-xs text-slate-500">{t(`ai.${l}`)}</div>
                  <div className="text-2xl font-bold tabular-nums">{k === 'brier' ? num(m[k], lang, 3) : pct(m[k], lang)}</div>
                </div>
              ))}
            </div>
            <p className="mt-3 text-xs text-slate-500">{t('ai.safeHint')} · n={num(m.n, lang, 0)} · train {m.train_days} / test {m.test_days} {t('ai.days').toLowerCase()} · {(o.active || o.latest).message}</p>
          </>
        ) : <p className="text-sm text-slate-500">{t('ai.noMetrics')} {o.latest?.message}</p>}
      </Card>

      <div className="grid gap-6 xl:grid-cols-2">
        <ChartCard title={t('ai.heatmap')} subtitle={t('ai.heatHint')} badge={badge} height="auto"
          rows={heat?.cells} columns={[{ key: 'weekday', label: t('sched.weekday'), fmt: (v) => WD_SHORT[lang][v] }, { key: 'hour', label: 'Saat' }, { key: 'rate', label: '%', fmt: (v) => pct(v, lang) }, { key: 'n', label: 'n' }]}>
          <div className="overflow-x-auto">
            <table className="w-full border-separate" style={{ borderSpacing: 2 }}>
              <thead><tr><th />{hours.map((h) => <th key={h} className="text-[11px] font-normal text-slate-500">{h}</th>)}</tr></thead>
              <tbody>
                {[0, 1, 2, 3, 4].map((wd) => (
                  <tr key={wd}><th className="pr-2 text-right text-xs font-medium text-slate-500">{WD_SHORT[lang][wd]}</th>
                    {hours.map((h) => {
                      const c = cell(wd, h)
                      return <td key={h} title={c ? `${WD_SHORT[lang][wd]} ${h}:00 — ${pct(c.rate, lang)} (n=${c.n})` : '—'}
                        className="h-9 min-w-[28px] rounded-md transition hover:ring-2 hover:ring-emerald-500" style={{ background: c ? seq(c.rate * 1.6, theme === 'dark') : 'transparent' }} />
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
            <div className="mt-3 flex items-center gap-2 text-xs text-slate-500">0%
              <div className="h-2 w-40 rounded" style={{ background: `linear-gradient(90deg, ${seq(0, theme === 'dark')}, ${seq(1, theme === 'dark')})` }} />≥60%</div>
          </div>
        </ChartCard>

        <ChartCard title={t('ai.profile')} subtitle={t('ai.profileHint')} badge={badge} rows={profile?.points}
          columns={[{ key: 'time', label: 'Saat' }, { key: 'probability', label: t('ai.probability'), fmt: (v) => pct(v, lang) }, { key: 'phase', label: '', fmt: (v) => t(`phase.${v}`) }]}
          actions={<div className="w-44"><Select value={bid} onChange={(e) => setBoardId(e.target.value)}>{(boards?.boards || []).map((b) => <option key={b.id} value={b.id}>{b.classroom}</option>)}</Select></div>}>
          {profile?.available ? (
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={profile.points} margin={{ left: -10, right: 8 }}>
                <defs><linearGradient id="gP" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor={ct.series[1]} stopOpacity={0.35} /><stop offset="1" stopColor={ct.series[1]} stopOpacity={0} /></linearGradient></defs>
                <CartesianGrid vertical={false} stroke={ct.grid} />
                <XAxis dataKey="time" {...ct.axisProps} minTickGap={24} />
                <YAxis {...ct.axisProps} domain={[0, 1]} tickFormatter={(v) => pct(v, lang, 0)} width={50} />
                <Tooltip {...ct.tooltip} formatter={(v, _n, p) => [`${pct(v, lang)} · ${t(`phase.${p.payload.phase}`)}`, t('ai.probability')]} />
                <Area type="stepAfter" dataKey="probability" stroke={ct.series[1]} strokeWidth={2} fill="url(#gP)" />
              </AreaChart>
            </ResponsiveContainer>
          ) : <div className="flex h-full items-center justify-center text-sm text-slate-500">{t('ai.noMetrics')}</div>}
        </ChartCard>
      </div>

      <div className="grid gap-6 xl:grid-cols-3">
        <Card title={t('ai.compare')} subtitle={t('ai.compareHint')} badge={badge} className="xl:col-span-2">
          {cmp ? (
            <div className="grid gap-4 sm:grid-cols-2">
              {[['timer', Timer, 'bg-slate-50 dark:bg-white/5'], ['ai', BrainCircuit, 'bg-emerald-50 ring-1 ring-emerald-500/30 dark:bg-emerald-500/10']].map(([k, Icon, cls]) => (
                <div key={k} className={`rounded-2xl p-4 ${cls}`}>
                  <div className="mb-2 flex items-center gap-2 font-semibold"><Icon size={18} />{t(k === 'ai' ? 'ai.aiPolicy' : 'ai.timer')}{k === 'timer' && ` (${cmp.timer_min} ${t('common.minutes')})`}</div>
                  <dl className="grid grid-cols-2 gap-y-1 text-sm">
                    <dt className="text-slate-500">{t('ai.sleepMin')}</dt><dd className="text-right font-bold tabular-nums">{num(cmp[k].sleep_minutes, lang, 0)}</dd>
                    <dt className="text-slate-500">{t('ai.wrongMin')}</dt><dd className="text-right font-bold tabular-nums">{num(cmp[k].wrong_sleep_minutes, lang, 0)}</dd>
                    <dt className="text-slate-500">{t('ai.wrongEp')}</dt><dd className="text-right font-bold tabular-nums">{num(cmp[k].wrong_sleep_episodes, lang, 0)}</dd>
                    <dt className="text-slate-500">/100 {t('ai.sleepMin').toLowerCase()}</dt><dd className="text-right tabular-nums">{num(cmp[k].wrong_per_100_sleep_min, lang, 1)}</dd>
                  </dl>
                </div>
              ))}
            </div>
          ) : <p className="text-sm text-slate-500">{t('ai.noMetrics')}</p>}
        </Card>
        <ChartCard title={t('ai.importance')} badge={badge} height={300} rows={o.feature_importance}
          columns={[{ key: lang === 'en' ? 'label_en' : 'label_tr', label: '' }, { key: 'importance', label: '%', fmt: (v) => pct(v, lang) }]}>
          {o.feature_importance?.length ? (
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={o.feature_importance.slice(0, 8)} layout="vertical" margin={{ left: 10, right: 16 }} barCategoryGap={2}>
                <XAxis type="number" hide />
                <YAxis type="category" dataKey={lang === 'en' ? 'label_en' : 'label_tr'} width={150} {...ct.axisProps} />
                <Tooltip {...ct.tooltip} formatter={(v) => pct(v, lang)} />
                <Bar dataKey="importance" fill={ct.series[0]} radius={[0, 4, 4, 0]} maxBarSize={18} />
              </BarChart>
            </ResponsiveContainer>
          ) : <div className="flex h-full items-center justify-center text-sm text-slate-500">{t('ai.noMetrics')}</div>}
        </ChartCard>
      </div>

      <div className="grid gap-6 xl:grid-cols-3">
        <Card title={t('ai.reasons')} badge={badge}>
          <ul className="space-y-2 text-sm">
            {o.reasons.map((r) => (
              <li key={r.code} className="flex items-start justify-between gap-3"><span className="text-slate-700 dark:text-slate-300">{r[lang].replace(/\{.*?\}/g, '…')}</span><b className="tabular-nums">{r.count}</b></li>
            ))}
          </ul>
        </Card>
        <Card title={t('ai.decisions')} badge={badge} className="xl:col-span-2">
          <div className="max-h-[420px] overflow-auto">
            <table className="w-full text-left text-sm">
              <thead className="sticky top-0 bg-white text-xs uppercase text-slate-500 dark:bg-navy-900"><tr>
                <th className="py-2 pr-2">⏱</th><th className="pr-2">{t('ai.board')}</th><th className="pr-2">{t('ai.action')}</th><th className="pr-2">{t('ai.probability')}</th><th>{t('boards.reason')} / {t('ai.explanation')}</th></tr></thead>
              <tbody>
                {(decisions || []).map((d) => (
                  <tr key={d.id} className="border-t border-slate-100 align-top dark:border-white/5">
                    <td className="py-2 pr-2 text-xs text-slate-500">{dateTime(d.ts, lang)}</td>
                    <td className="pr-2 font-medium">{d.classroom || d.board_id}</td>
                    <td className="pr-2"><span className="rounded-full bg-slate-100 px-2 py-0.5 text-xs dark:bg-white/10">{t(`actions.${d.action}`, d.action)}</span>{!d.executed && <span className="ml-1 text-[10px] text-violet-500">observe</span>}</td>
                    <td className="pr-2 tabular-nums">{d.probability != null ? pct(d.probability, lang, 0) : '—'}</td>
                    <td className="text-xs">
                      {d.reasons.slice(-2).map((r, i) => <div key={i}>{r[lang]}</div>)}
                      {d.explanation?.length > 0 && <div className="mt-1 text-slate-500">{d.explanation.map((x) => `${x.label} ${x.effect > 0 ? '↑' : '↓'}`).join(' · ')}</div>}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      </div>

      <Card title={t('ai.history')}>
        <table className="w-full text-left text-sm">
          <thead className="text-xs uppercase text-slate-500"><tr><th className="py-2">#</th><th>{t('rep.date')}</th><th>{t('ai.status')}</th><th>{t('ai.samples')}</th><th>{t('ai.days')}</th><th>{t('ai.safeRecall')}</th><th>{t('ai.auc')}</th></tr></thead>
          <tbody>{o.history.map((h) => (
            <tr key={h.id} className="border-t border-slate-100 dark:border-white/5"><td className="py-2">{h.id}{h.is_active && ' ✅'}</td><td>{dateTime(h.ts, lang)}</td>
              <td>{t(`ai.statuses.${h.status}`, h.status)}</td><td className="tabular-nums">{num(h.n_samples, lang, 0)}</td><td>{h.n_days}</td>
              <td className="tabular-nums">{pct(h.metrics?.safe_recall, lang)}</td><td className="tabular-nums">{h.metrics?.roc_auc != null ? num(h.metrics.roc_auc, lang, 3) : '—'}</td></tr>
          ))}</tbody>
        </table>
      </Card>
    </div>
  )
}
