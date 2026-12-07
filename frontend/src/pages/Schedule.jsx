import { useEffect, useState } from 'react'
import { CalendarPlus, FileUp, LayoutTemplate, Plus, Trash2 } from 'lucide-react'
import { api } from '../lib/api'
import { useApp, usePoll } from '../lib/store'
import { WEEKDAYS, WD_SHORT } from '../lib/format'
import { Button, Card, ErrorBox, Field, FilePick, Input, Modal, Select } from '../components/ui'

const KIND_STYLE = {
  lesson: 'bg-emerald-500/90 text-white',
  lunch: 'bg-amber-400/90 text-amber-950',
  free: 'bg-indigo-500/85 text-white',
  break: 'bg-slate-200/70 text-slate-500 dark:bg-white/5 dark:text-slate-400',
}
const toMin = (hm) => { const [h, m] = hm.split(':').map(Number); return h * 60 + m }

export default function Schedule() {
  const { t, lang, source, can, notify } = useApp()
  const [classroom, setClassroom] = useState('')
  const q = `/api/schedule?source=${source}${classroom !== '' ? `&classroom_id=${classroom}` : ''}`
  const { data, error, reload } = usePoll(q, source === 'demo' ? 10000 : 0, [q])
  const { data: rooms, reload: reloadRooms } = usePoll(`/api/classrooms?source=${source}`, 0, [source])
  const [modal, setModal] = useState(null)
  const admin = can('admin')
  const del = async (path) => { if (!confirm(t('common.confirmDelete'))) return; await api(path, { method: 'DELETE' }); reload() }

  const open = toMin(data?.school_open || '07:30'), close = toMin(data?.school_close || '17:30')
  const span = close - open
  const nowDate = data ? new Date(data.now) : null
  const nowMin = nowDate ? nowDate.getHours() * 60 + nowDate.getMinutes() : null
  const days = (data?.week || []).filter((d) => d.weekday < 5 || d.blocks.length)

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end gap-3">
        <div className="w-64"><Field label={t('sched.classroom')}>
          <Select value={classroom} onChange={(e) => setClassroom(e.target.value)}>
            <option value="">{t('common.default')}</option>
            {(rooms || []).map((r) => <option key={r.id} value={r.id}>{r.name}</option>)}
          </Select></Field></div>
        {admin && <div className="flex flex-wrap gap-2">
          <Button icon={Plus} onClick={() => setModal({ type: 'period', value: { weekday: 0, start: '08:30', end: '09:10', kind: 'lesson', subject: '' } })}>{t('sched.addPeriod')}</Button>
          <Button variant="outline" icon={FileUp} onClick={() => setModal({ type: 'csv' })}>{t('sched.importCsv')}</Button>
          <Button variant="outline" icon={LayoutTemplate} onClick={() => setModal({ type: 'template' })}>{t('sched.template')}</Button>
          <Button variant="outline" icon={CalendarPlus} onClick={() => setModal({ type: 'room' })}>{t('sched.newClassroom')}</Button>
        </div>}
      </div>
      <ErrorBox error={error} />
      {data?.uses_default && <div className="rounded-xl bg-sky-50 p-3 text-sm text-sky-800 dark:bg-sky-500/10 dark:text-sky-200">{t('sched.usesDefault')}</div>}

      {data && (
        <Card title={`${t('sched.title')} · ${data.school_open}–${data.school_close}`} subtitle={t('sched.breaksAuto')}
          actions={<div className="flex flex-wrap gap-3 text-xs">{Object.keys(KIND_STYLE).map((k) => <span key={k} className="inline-flex items-center gap-1.5"><span className={`h-3 w-3 rounded ${KIND_STYLE[k]}`} />{t(`sched.kinds.${k}`)}</span>)}</div>}>
          <div className="overflow-x-auto">
            <div className="grid min-w-[760px]" style={{ gridTemplateColumns: `56px repeat(${days.length}, minmax(0,1fr))` }}>
              <div />
              {days.map((d) => (
                <div key={d.date} className="pb-2 text-center text-sm font-semibold">
                  {WD_SHORT[lang][d.weekday]} <span className="text-xs font-normal text-slate-500">{d.date.slice(5)}</span>
                  {d.holiday && <span className="ml-1 text-xs text-rose-500">🏖</span>}
                </div>
              ))}
              <div className="relative" style={{ height: span * 1.1 }}>
                {Array.from({ length: Math.floor(span / 60) + 1 }, (_, i) => (
                  <div key={i} className="absolute right-2 -translate-y-2 text-[11px] text-slate-400" style={{ top: (60 - (open % 60)) % 60 * 1.1 + i * 66 }}>
                    {String(Math.ceil(open / 60) + i).padStart(2, '0')}:00
                  </div>
                ))}
              </div>
              {days.map((d) => {
                const isToday = nowDate && d.date === data.now.slice(0, 10)
                return (
                  <div key={d.date} className={`relative mx-0.5 rounded-xl ${isToday ? 'bg-emerald-50/60 dark:bg-emerald-500/5' : 'bg-slate-50 dark:bg-white/[.02]'}`} style={{ height: span * 1.1 }}>
                    {d.blocks.map((b, i) => {
                      const top = (toMin(b.start) - open) * 1.1, h = (toMin(b.end) - toMin(b.start)) * 1.1
                      const period = (data.periods || []).find((p) => p.weekday === d.weekday && p.start === b.start)
                      return (
                        <button key={i} disabled={!admin || !period || b.override} onClick={() => setModal({ type: 'period', value: period })}
                          className={`absolute inset-x-1 overflow-hidden rounded-lg px-2 text-left text-[11px] leading-tight transition hover:brightness-105 ${KIND_STYLE[b.kind] || KIND_STYLE.break} ${b.override ? 'ring-2 ring-orange-400' : ''}`}
                          style={{ top, height: Math.max(h - 2, 6) }} title={`${b.start}–${b.end} ${b.subject || t(`sched.kinds.${b.kind}`)}`}>
                          {h > 22 && <><div className="font-semibold">{b.subject || t(`sched.kinds.${b.kind}`)}</div><div className="opacity-80">{b.start}–{b.end}</div></>}
                        </button>
                      )
                    })}
                    {isToday && nowMin >= open && nowMin <= close && (
                      <div className="pointer-events-none absolute inset-x-0 z-10 flex items-center" style={{ top: (nowMin - open) * 1.1 }}>
                        <span className="h-2.5 w-2.5 -translate-x-1 rounded-full bg-rose-500" /><span className="h-0.5 flex-1 bg-rose-500" />
                      </div>
                    )}
                  </div>
                )
              })}
            </div>
          </div>
        </Card>
      )}

      <div className="grid gap-6 lg:grid-cols-2">
        <Card title={t('sched.holidays')} actions={admin && <Button size="sm" icon={Plus} onClick={() => setModal({ type: 'holiday' })}>{t('sched.addHoliday')}</Button>}>
          <ul className="divide-y divide-slate-100 text-sm dark:divide-white/5">
            {(data?.holidays || []).map((h) => (
              <li key={h.id} className="flex items-center justify-between py-2"><span><b>{h.name || '—'}</b> · {h.start_date} → {h.end_date}</span>
                {admin && <button onClick={() => del(`/api/holidays/${h.id}`)} className="text-rose-500" aria-label={t('common.delete')}><Trash2 size={16} /></button>}</li>
            ))}
            {!data?.holidays?.length && <li className="py-2 text-slate-500">{t('common.none')}</li>}
          </ul>
        </Card>
        <Card title={t('sched.overrides')} actions={admin && <Button size="sm" icon={Plus} onClick={() => setModal({ type: 'override' })}>{t('sched.addOverride')}</Button>}>
          <ul className="divide-y divide-slate-100 text-sm dark:divide-white/5">
            {(data?.overrides || []).slice(0, 12).map((o) => (
              <li key={o.id} className="flex items-center justify-between py-2"><span>{o.date} · {o.start}–{o.end} · <b>{t(`sched.kinds.${o.kind}`, o.kind)}</b> {o.note && `· ${o.note}`}</span>
                {admin && <button onClick={() => del(`/api/schedule/overrides/${o.id}`)} className="text-rose-500" aria-label={t('common.delete')}><Trash2 size={16} /></button>}</li>
            ))}
            {!data?.overrides?.length && <li className="py-2 text-slate-500">{t('common.none')}</li>}
          </ul>
        </Card>
      </div>

      <PeriodModal m={modal} classroom={classroom} onClose={() => setModal(null)} onSaved={() => { setModal(null); reload(); notify(t('common.saved')) }} />
      <CsvModal open={modal?.type === 'csv'} onClose={() => setModal(null)} onSaved={(n) => { setModal(null); reload(); reloadRooms(); notify(`${n} ✓`) }} />
      <TemplateModal open={modal?.type === 'template'} classroom={classroom} onClose={() => setModal(null)} onSaved={() => { setModal(null); reload(); notify(t('common.saved')) }} />
      <SimpleForm open={modal?.type === 'holiday'} title={t('sched.addHoliday')} path="/api/holidays" onClose={() => setModal(null)} onSaved={() => { setModal(null); reload() }}
        fields={[['name', t('sched.name'), 'text', ''], ['start_date', t('sched.start'), 'date', ''], ['end_date', t('sched.end'), 'date', '']]} />
      <SimpleForm open={modal?.type === 'override'} title={t('sched.addOverride')} path="/api/schedule/overrides" onClose={() => setModal(null)} onSaved={() => { setModal(null); reload() }}
        extra={{ classroom_id: classroom === '' ? null : Number(classroom) }}
        fields={[['date', t('sched.date'), 'date', ''], ['start', t('sched.start'), 'time', '09:20'], ['end', t('sched.end'), 'time', '10:00'],
          ['kind', t('sched.kind'), ['cancelled', 'free', 'lesson', 'lunch'], 'cancelled'], ['note', t('sched.note'), 'text', '']]} />
      <SimpleForm open={modal?.type === 'room'} title={t('sched.newClassroom')} path="/api/classrooms" onClose={() => setModal(null)} onSaved={() => { setModal(null); reloadRooms() }}
        fields={[['name', t('sched.name'), 'text', ''], ['building', 'Bina / Building', 'text', '']]} />
    </div>
  )
}

function PeriodModal({ m, classroom, onClose, onSaved }) {
  const { t, lang } = useApp()
  const [form, setForm] = useState(null)
  const [error, setError] = useState(null)
  const open = m?.type === 'period'
  useEffect(() => { setForm(open ? { ...m.value } : null); setError(null) }, [open, m?.value])
  if (!open || !form) return null
  const body = { classroom_id: classroom === '' ? null : Number(classroom), weekday: Number(form.weekday), start: form.start, end: form.end, kind: form.kind, subject: form.subject || '' }
  const save = async () => {
    try { await api(form.id ? `/api/schedule/periods/${form.id}` : '/api/schedule/periods', { method: form.id ? 'PUT' : 'POST', body }); setForm(null); onSaved() } catch (e) { setError(e) }
  }
  const remove = async () => { await api(`/api/schedule/periods/${form.id}`, { method: 'DELETE' }); setForm(null); onSaved() }
  return (
    <Modal open onClose={() => { setForm(null); onClose() }} title={form.id ? t('common.edit') : t('sched.addPeriod')}>
      <div className="grid grid-cols-2 gap-3">
        <Field label={t('sched.weekday')}><Select value={form.weekday} onChange={(e) => setForm({ ...form, weekday: e.target.value })}>{WEEKDAYS[lang].map((d, i) => <option key={i} value={i}>{d}</option>)}</Select></Field>
        <Field label={t('sched.kind')}><Select value={form.kind} onChange={(e) => setForm({ ...form, kind: e.target.value })}>{['lesson', 'lunch', 'free', 'break'].map((k) => <option key={k} value={k}>{t(`sched.kinds.${k}`)}</option>)}</Select></Field>
        <Field label={t('sched.start')}><Input type="time" value={form.start} onChange={(e) => setForm({ ...form, start: e.target.value })} /></Field>
        <Field label={t('sched.end')}><Input type="time" value={form.end} onChange={(e) => setForm({ ...form, end: e.target.value })} /></Field>
        <div className="col-span-2"><Field label={t('sched.subject')}><Input value={form.subject || ''} onChange={(e) => setForm({ ...form, subject: e.target.value })} /></Field></div>
      </div>
      <ErrorBox error={error} />
      <div className="mt-4 flex gap-2"><Button onClick={save}>{t('common.save')}</Button>{form.id && <Button variant="danger" icon={Trash2} onClick={remove}>{t('common.delete')}</Button>}</div>
    </Modal>
  )
}

function CsvModal({ open, onClose, onSaved }) {
  const { t } = useApp()
  const [text, setText] = useState('classroom,weekday,start,end,kind,subject\n9-A,Pazartesi,08:30,09:10,lesson,Matematik\n')
  const [replace, setReplace] = useState(true)
  const [error, setError] = useState(null)
  const submit = async () => { try { onSaved((await api('/api/schedule/import', { method: 'POST', body: { csv: text, replace } })).imported) } catch (e) { setError(e) } }
  return (
    <Modal open={open} onClose={onClose} title={t('sched.importCsv')} wide>
      <p className="mb-2 text-sm text-slate-500">{t('sched.csvHelp')}</p>
      <textarea className="h-56 w-full rounded-xl border border-slate-300 p-3 font-mono text-xs dark:border-white/15 dark:bg-navy-950" value={text} onChange={(e) => setText(e.target.value)} />
      <label className="my-2 flex items-center gap-2 text-sm"><input type="checkbox" checked={replace} onChange={(e) => setReplace(e.target.checked)} />{t('sched.replace')}</label>
      <ErrorBox error={error} />
      <div className="mt-3 flex gap-2"><FilePick label="📄 .csv" onText={setText} /><Button onClick={submit}>{t('common.import')}</Button></div>
    </Modal>
  )
}

function TemplateModal({ open, classroom, onClose, onSaved }) {
  const { t } = useApp()
  const [f, setF] = useState({ start: '08:30', lesson_min: 40, break_min: 10, lessons_before_lunch: 5, lunch_min: 45, lessons_after_lunch: 3 })
  const submit = async () => { await api('/api/schedule/template', { method: 'POST', body: { ...f, classroom_id: classroom === '' ? null : Number(classroom) } }); onSaved() }
  const num = (k, label) => <Field label={label}><Input type="number" value={f[k]} onChange={(e) => setF({ ...f, [k]: Number(e.target.value) })} /></Field>
  return (
    <Modal open={open} onClose={onClose} title={t('sched.template')}>
      <p className="mb-3 text-sm text-slate-500">{t('sched.templateHint')}</p>
      <div className="grid grid-cols-2 gap-3">
        <Field label={t('sched.start')}><Input type="time" value={f.start} onChange={(e) => setF({ ...f, start: e.target.value })} /></Field>
        {num('lesson_min', t('sched.lessonMin'))}{num('break_min', t('sched.breakMin'))}{num('lunch_min', t('sched.lunchMin'))}
        {num('lessons_before_lunch', t('sched.lessonsBefore'))}{num('lessons_after_lunch', t('sched.lessonsAfter'))}
      </div>
      <Button className="mt-4" onClick={submit}>{t('common.save')}</Button>
    </Modal>
  )
}

export function SimpleForm({ open, title, path, fields, onClose, onSaved, extra = {} }) {
  const { t } = useApp()
  const init = () => Object.fromEntries(fields.map(([k, , , d]) => [k, d]))
  const [form, setForm] = useState(init)
  const [error, setError] = useState(null)
  const submit = async () => { try { await api(path, { method: 'POST', body: { ...form, ...extra } }); setForm(init()); setError(null); onSaved() } catch (e) { setError(e) } }
  return (
    <Modal open={open} onClose={onClose} title={title}>
      <div className="space-y-3">
        {fields.map(([k, label, type]) => (
          <Field key={k} label={label}>{Array.isArray(type)
            ? <Select value={form[k]} onChange={(e) => setForm({ ...form, [k]: e.target.value })}>{type.map((o) => <option key={o} value={o}>{t(`sched.kinds.${o}`, o)}</option>)}</Select>
            : <Input type={type} value={form[k]} onChange={(e) => setForm({ ...form, [k]: e.target.value })} />}</Field>
        ))}
        <ErrorBox error={error} />
        <Button onClick={submit}>{t('common.save')}</Button>
      </div>
    </Modal>
  )
}
