import { useState } from 'react'
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { Download, FileSpreadsheet, FlaskConical, Plus, Trash2 } from 'lucide-react'
import { api, download } from '../lib/api'
import { useApp, usePoll } from '../lib/store'
import { dateTime, num, pct, shortDate, WEEKDAYS } from '../lib/format'
import { Button, Card, DataBadge, ErrorBox, Field, FilePick, Input, Modal, Segmented, Select, Stat } from '../components/ui'
import { ChartCard, Legend, useChartTheme } from '../components/charts'

export default function Reports() {
  const { t, lang, source, can, notify } = useApp()
  const [period, setPeriod] = useState('week')
  const [date, setDate] = useState('')
  const q = `source=${source}&period=${period}${date ? `&date=${date}` : ''}`
  const { data: r, error } = usePoll(`/api/reports/summary?${q}`, 0, [q])
  const { data: meas, reload: reloadMeas } = usePoll('/api/measurements')
  const [adding, setAdding] = useState(false)
  const ct = useChartTheme()
  const pctVal = (v) => (v == null ? '—' : pct(v / 100, lang))

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end gap-3">
        <Field label={t('rep.period')}><Segmented value={period} onChange={setPeriod} options={['day', 'week', 'month'].map((p) => ({ value: p, label: t(`rep.${p}`) }))} /></Field>
        <div className="w-48"><Field label={t('rep.date')}><Input type="date" value={date} onChange={(e) => setDate(e.target.value)} /></Field></div>
        <div className="ml-auto flex gap-2">
          <Button variant="outline" icon={FileSpreadsheet} onClick={() => download(`/api/reports/export.csv?${q}`, `tahta-uykuda-${period}.csv`).catch((e) => notify(e.message, 'error'))}>{t('rep.csv')}</Button>
          <Button icon={Download} onClick={() => download(`/api/reports/export.pdf?${q}&lang=${lang}`, `tahta-uykuda-${period}.pdf`).catch((e) => notify(e.message, 'error'))}>{t('rep.pdf')}</Button>
        </div>
      </div>
      <ErrorBox error={error} />
      <div className="rounded-2xl border border-violet-200 bg-violet-50/60 p-4 text-sm text-violet-900 dark:border-violet-500/30 dark:bg-violet-500/10 dark:text-violet-200">
        <FlaskConical size={16} className="mr-1 inline" /><b>{t('rep.method')}:</b> {t('rep.methodText')}
      </div>

      {r && (
        <>
          <h3 className="flex items-center gap-2 text-sm font-semibold text-slate-600 dark:text-slate-300">{t('rep.estimated')} · {r.start} → {r.end} <DataBadge label={r.data_label} /></h3>
          <div className="kpi-grid">
            <Stat label={t('rep.saved')} value={`${num(r.estimated.saved_kwh, lang, 2)} kWh`} badge={<DataBadge label={r.data_label} />} />
            <Stat tone="blue" label={t('rep.sleepHours')} value={`${num(r.estimated.sleep_hours, lang, 1)} ${t('common.hours')}`} />
            <Stat tone="amber" label={t('calc.money')} value={`${num(r.estimated.money, lang, 2)} ₺`} />
            <Stat tone="teal" label={t('calc.co2Saved')} value={`${num(r.estimated.co2_kg, lang, 2)} kg`} />
            <Stat tone="navy" label={t('rep.savingsPct')} value={pctVal(r.estimated.savings_percent)} />
          </div>

          <div className="grid gap-6 xl:grid-cols-2">
            <ChartCard title={t('rep.daily')} badge={<DataBadge label={r.data_label} />} rows={r.days}
              columns={[{ key: 'date', label: t('rep.date') }, { key: 'saved_kwh', label: 'kWh' }, { key: 'sleep_hours', label: t('rep.sleepHours') }, { key: 'sleeps', label: t('ai.successful') }, { key: 'interrupted', label: t('ai.interrupted') }]}>
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={r.days} margin={{ left: -10, right: 8 }}>
                  <CartesianGrid vertical={false} stroke={ct.grid} />
                  <XAxis dataKey="date" {...ct.axisProps} tickFormatter={(v) => shortDate(v, lang)} minTickGap={12} />
                  <YAxis {...ct.axisProps} unit=" kWh" width={70} />
                  <Tooltip {...ct.tooltip} labelFormatter={(v) => shortDate(v, lang)} formatter={(v) => `${num(v, lang, 2)} kWh`} />
                  <Bar dataKey="saved_kwh" name={t('rep.saved')} fill={ct.series[0]} radius={[4, 4, 0, 0]} maxBarSize={36} />
                </BarChart>
              </ResponsiveContainer>
            </ChartCard>

            <Card title={t('rep.measured')} badge={<DataBadge label="measured" />}>
              {r.measured.available ? (
                <div className="space-y-4">
                  <div className="grid grid-cols-3 gap-3 text-center">
                    <div className="rounded-2xl bg-slate-50 p-3 dark:bg-white/5"><div className="text-xs text-slate-500">{t('rep.baselineAvg')}</div><div className="text-2xl font-bold">{num(r.measured.baseline_avg_kwh_per_day, lang, 3)}</div><div className="text-xs text-slate-500">n={r.measured.n_baseline}</div></div>
                    <div className="rounded-2xl bg-slate-50 p-3 dark:bg-white/5"><div className="text-xs text-slate-500">{t('rep.afterAvg')}</div><div className="text-2xl font-bold">{num(r.measured.after_avg_kwh_per_day, lang, 3)}</div><div className="text-xs text-slate-500">n={r.measured.n_after}</div></div>
                    <div className="rounded-2xl bg-emerald-50 p-3 dark:bg-emerald-500/10"><div className="text-xs text-slate-500">{t('rep.savingsPct')}</div><div className="text-2xl font-bold text-emerald-600">{pctVal(r.measured.savings_percent)}</div></div>
                  </div>
                  {r.measured.normalized && <p className="text-sm">{t('rep.normalized')}: {num(r.measured.normalized.baseline_kwh_per_lesson_hour, lang, 3)} → {num(r.measured.normalized.after_kwh_per_lesson_hour, lang, 3)} kWh ({pctVal(r.measured.normalized.savings_percent)})</p>}
                  {r.measured.similar_days?.length > 0 && <>
                    <h4 className="text-sm font-semibold">{t('rep.similarDays')}</h4>
                    <Legend items={[{ label: t('dash.baseline'), color: ct.neutral }, { label: t('dash.after'), color: ct.series[0] }]} />
                    <div style={{ height: 180 }}><ResponsiveContainer width="100%" height="100%">
                      <BarChart data={r.measured.similar_days.map((d) => ({ ...d, day: WEEKDAYS[lang][d.weekday] }))} margin={{ left: -10 }} barGap={2}>
                        <CartesianGrid vertical={false} stroke={ct.grid} />
                        <XAxis dataKey="day" {...ct.axisProps} /><YAxis {...ct.axisProps} unit=" kWh" width={70} />
                        <Tooltip {...ct.tooltip} formatter={(v) => `${num(v, lang, 3)} kWh`} />
                        <Bar dataKey="baseline" name={t('dash.baseline')} fill={ct.neutral} radius={[4, 4, 0, 0]} maxBarSize={28} />
                        <Bar dataKey="after" name={t('dash.after')} fill={ct.series[0]} radius={[4, 4, 0, 0]} maxBarSize={28} />
                      </BarChart>
                    </ResponsiveContainer></div>
                  </>}
                </div>
              ) : <p className="text-sm text-slate-500">{source === 'demo' ? t('label.demoHint') : t('rep.noMeasured')}</p>}
            </Card>
          </div>

          <div className="grid gap-6 xl:grid-cols-2">
            <Card title={t('rep.aiPerf')} badge={<DataBadge label={r.data_label} />}>
              <dl className="grid grid-cols-2 gap-y-2 text-sm">
                <dt>{t('dash.sleepsToday')}</dt><dd className="text-right font-semibold">{r.ai.sleeps}</dd>
                <dt>{t('ai.interrupted')}</dt><dd className="text-right font-semibold">{r.ai.interrupted}</dd>
                <dt>{t('dash.liveCorrect')}</dt><dd className="text-right font-semibold">{pct(r.ai.correct_rate, lang)}</dd>
                <dt>{t('ai.reports')}</dt><dd className="text-right font-semibold">{r.ai.teacher_reports}</dd>
                <dt>{t('ai.overrides')}</dt><dd className="text-right font-semibold">{r.ai.teacher_overrides}</dd>
                <dt>{t('ai.safeRecall')} (model)</dt><dd className="text-right font-semibold">{pct(r.ai.model_metrics?.safe_recall, lang)}</dd>
              </dl>
            </Card>
            <Card title={t('rep.incorrect')} badge={<DataBadge label={r.data_label} />}>
              <ul className="max-h-60 space-y-1 overflow-auto text-sm">
                {r.incorrect_sleeps.map((w, i) => <li key={i} className="rounded-lg bg-amber-50 px-3 py-1.5 dark:bg-amber-500/10">{dateTime(w.start_ts, lang)} · {w.board_id} · {w.mode} · {t(`demo.by.${w.woke_by}`, w.woke_by)}</li>)}
                {!r.incorrect_sleeps.length && <li className="text-slate-500">{t('common.none')}</li>}
              </ul>
            </Card>
          </div>
        </>
      )}

      <Card title={t('rep.measurements')} badge={<DataBadge label="measured" />} subtitle={t('rep.importHelp')}
        actions={can('admin') && <>
          <FilePick label={t('common.import')} onText={async (csv) => { try { const x = await api('/api/measurements/import', { method: 'POST', body: { csv } }); notify(`${x.imported} ✓`); reloadMeas() } catch (e) { notify(e.message, 'error') } }} />
          <Button icon={Plus} onClick={() => setAdding(true)}>{t('rep.addMeasurement')}</Button></>}>
        <div className="max-h-80 overflow-auto">
          <table className="w-full text-left text-sm">
            <thead className="text-xs uppercase text-slate-500"><tr><th className="py-2">{t('rep.date')}</th><th>{t('rep.phase')}</th><th>kWh</th><th>{t('rep.lessonHours')}</th><th>{t('ai.board')}</th><th>{t('sched.note')}</th><th /></tr></thead>
            <tbody>{(meas || []).map((m) => (
              <tr key={m.id} className="border-t border-slate-100 dark:border-white/5"><td className="py-1.5">{m.date}</td><td>{t(`dash.${m.phase}`)}</td><td className="tabular-nums">{num(m.kwh, lang, 3)}</td>
                <td>{m.lesson_hours ?? '—'}</td><td>{m.board_id || '—'}</td><td className="text-slate-500">{m.note}</td>
                <td>{can('admin') && <button aria-label={t('common.delete')} className="text-rose-500" onClick={async () => { await api(`/api/measurements/${m.id}`, { method: 'DELETE' }); reloadMeas() }}><Trash2 size={15} /></button>}</td></tr>
            ))}</tbody>
          </table>
        </div>
      </Card>
      <MeasurementModal open={adding} onClose={() => setAdding(false)} onSaved={() => { setAdding(false); reloadMeas() }} />
    </div>
  )
}

function MeasurementModal({ open, onClose, onSaved }) {
  const { t } = useApp()
  const [f, setF] = useState({ date: new Date().toISOString().slice(0, 10), phase: 'baseline', kwh: '', lesson_hours: '', board_id: '', note: '' })
  const [error, setError] = useState(null)
  const save = async () => {
    try {
      await api('/api/measurements', { method: 'POST', body: { ...f, kwh: Number(f.kwh), lesson_hours: f.lesson_hours === '' ? null : Number(f.lesson_hours), board_id: f.board_id || null } })
      onSaved()
    } catch (e) { setError(e) }
  }
  return (
    <Modal open={open} onClose={onClose} title={t('rep.addMeasurement')}>
      <div className="grid grid-cols-2 gap-3">
        <Field label={t('rep.date')}><Input type="date" value={f.date} onChange={(e) => setF({ ...f, date: e.target.value })} /></Field>
        <Field label={t('rep.phase')}><Select value={f.phase} onChange={(e) => setF({ ...f, phase: e.target.value })}><option value="baseline">{t('rep.baseline')}</option><option value="after">{t('rep.after')}</option></Select></Field>
        <Field label="kWh"><Input type="number" step="0.001" value={f.kwh} onChange={(e) => setF({ ...f, kwh: e.target.value })} /></Field>
        <Field label={t('rep.lessonHours')}><Input type="number" value={f.lesson_hours} onChange={(e) => setF({ ...f, lesson_hours: e.target.value })} /></Field>
        <Field label={t('ai.board')}><Input value={f.board_id} onChange={(e) => setF({ ...f, board_id: e.target.value })} /></Field>
        <Field label={t('sched.note')}><Input value={f.note} onChange={(e) => setF({ ...f, note: e.target.value })} /></Field>
      </div>
      <ErrorBox error={error} />
      <Button className="mt-4" onClick={save} disabled={f.kwh === ''}>{t('common.save')}</Button>
    </Modal>
  )
}
