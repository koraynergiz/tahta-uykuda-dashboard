import { useMemo, useState } from 'react'
import { KeyRound, Plus, Trash2 } from 'lucide-react'
import { api } from '../lib/api'
import { useApp, usePoll } from '../lib/store'
import { dateTime, num, pct, time } from '../lib/format'
import { BoardCard, TeacherControls } from '../components/BoardCard'
import { Button, Card, Empty, ErrorBox, Field, Input, Modal, Segmented, Select, StatusPill } from '../components/ui'

const FILTERS = ['all', 'active', 'sleep', 'override', 'offline', 'error']

export default function Boards() {
  const { t, lang, source, can } = useApp()
  const { data, error, reload } = usePoll(`/api/boards?source=${source}`, source === 'demo' ? 3000 : 10000, [source])
  const [filter, setFilter] = useState('all')
  const [selected, setSelected] = useState(null)
  const [adding, setAdding] = useState(false)
  const boards = data?.boards || []
  const counts = useMemo(() => boards.reduce((m, b) => ({ ...m, [b.status === 'countdown' ? 'active' : b.status]: (m[b.status === 'countdown' ? 'active' : b.status] || 0) + 1 }), {}), [boards])
  const shown = boards.filter((b) => filter === 'all' || b.status === filter || (filter === 'active' && b.status === 'countdown'))
  const current = boards.find((b) => b.id === selected)

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-sm text-slate-500">{t('boards.filter')}:</span>
          <Segmented value={filter} onChange={setFilter} options={FILTERS.map((f) => ({ value: f, label: `${f === 'all' ? t('common.all') : t(`status.${f}`)} (${f === 'all' ? boards.length : counts[f] || 0})` }))} />
        </div>
        {source === 'real' && can('admin') && <Button icon={Plus} onClick={() => setAdding(true)}>{t('boards.addBoard')}</Button>}
      </div>
      <ErrorBox error={error} />
      {data && !boards.length && <Empty>{t('boards.empty')}</Empty>}
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {shown.map((b) => <BoardCard key={b.id} b={b} onClick={() => setSelected(b.id)} />)}
      </div>

      {boards.length > 0 && (
        <Card title={t('boards.title')}>
          <div className="overflow-x-auto">
            <table className="w-full min-w-[900px] text-left text-sm">
              <thead className="text-xs uppercase text-slate-500"><tr>
                {['classroom', 'device', 'connection', 'status', 'current', 'next', 'lastTouch', 'sleepFor', 'power', 'confidence', 'reason'].map((k) => <th key={k} className="py-2 pr-3">{t(`boards.${k}`)}</th>)}
              </tr></thead>
              <tbody>
                {boards.map((b) => (
                  <tr key={b.id} onClick={() => setSelected(b.id)} className="cursor-pointer border-t border-slate-100 hover:bg-slate-50 dark:border-white/5 dark:hover:bg-white/5">
                    <td className="py-2 pr-3 font-semibold">{b.classroom}</td>
                    <td className="pr-3 text-slate-500">{b.device_name}</td>
                    <td className="pr-3">{b.connection === 'online' ? t('boards.online') : t('status.offline')}</td>
                    <td className="pr-3"><StatusPill status={b.status} /></td>
                    <td className="pr-3">{t(`phase.${b.phase}`, b.phase)}</td>
                    <td className="pr-3">{time(b.next_lesson, lang)}</td>
                    <td className="pr-3">{time(b.last_interaction, lang)}</td>
                    <td className="pr-3">{b.sleep_minutes ? `${b.sleep_minutes} ${t('common.minutes')}` : '—'}</td>
                    <td className="pr-3 tabular-nums">{b.watts != null ? `${num(b.watts, lang, 0)} W` : '—'}</td>
                    <td className="pr-3 tabular-nums">{b.decision?.confidence != null ? pct(b.decision.confidence, lang, 0) : '—'}</td>
                    <td className="max-w-[280px] truncate text-slate-600 dark:text-slate-300">{b.decision?.reasons?.[0]?.[lang] || '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}

      <Modal open={!!current} onClose={() => setSelected(null)} title={current ? `${current.classroom} · ${current.device_name}` : ''} wide>
        {current && <BoardDetail b={current} onChange={reload} onDeleted={() => { setSelected(null); reload() }} />}
      </Modal>
      <AddBoard open={adding} onClose={() => { setAdding(false); reload() }} />
    </div>
  )
}

function BoardDetail({ b, onChange, onDeleted }) {
  const { t, lang, source, can, notify } = useApp()
  const reasons = b.decision?.reasons || []
  return (
    <div className="grid gap-6 lg:grid-cols-2">
      <div className="space-y-4">
        <div className="flex flex-wrap items-center gap-2"><StatusPill status={b.status} />
          {b.override && <span className="text-xs text-orange-600">{t(`cmd.${b.override.kind}`, b.override.kind)} → {time(b.override.until, lang)}</span>}
          {b.media && <span className="text-xs text-emerald-600">🎬 {t('boards.media')}</span>}
        </div>
        <div>
          <h4 className="mb-2 text-sm font-semibold">{t('boards.reason')}</h4>
          <ul className="space-y-1.5 text-sm">
            {reasons.length ? reasons.map((r, i) => <li key={i} className="rounded-xl bg-slate-50 px-3 py-2 dark:bg-white/5">{r[lang]}</li>) : <li className="text-slate-500">—</li>}
          </ul>
          {b.decision?.probability != null && <p className="mt-2 text-xs text-slate-500">{t('ai.probability')}: {pct(b.decision.probability, lang, 0)} · {b.decision.source}</p>}
        </div>
        <div>
          <h4 className="mb-2 text-sm font-semibold">{t('boards.capabilities')}</h4>
          <div className="flex flex-wrap gap-2 text-xs">
            {Object.entries(b.capabilities || {}).filter(([k]) => ['display_off', 'suspend', 'rtc_wake', 'simulated'].includes(k)).map(([k, v]) => (
              <span key={k} className={`rounded-full px-2 py-1 ${v ? 'bg-emerald-50 text-emerald-700 dark:bg-emerald-500/10 dark:text-emerald-300' : 'bg-slate-100 text-slate-500 dark:bg-white/5'}`}>{v ? '✓' : '✗'} {k}</span>
            ))}
          </div>
          {b.last_seen && <p className="mt-2 text-xs text-slate-500">last seen {dateTime(b.last_seen, lang)} · agent {b.agent_version}</p>}
        </div>
      </div>
      <div className="space-y-4">
        <h4 className="text-sm font-semibold">{t('boards.teacher')}</h4>
        <TeacherControls board={b} onDone={onChange} />
        {source === 'real' && can('admin') && <BoardConfig b={b} onSaved={() => { notify(t('common.saved')); onChange() }} onDeleted={onDeleted} />}
      </div>
    </div>
  )
}

function BoardConfig({ b, onSaved, onDeleted }) {
  const { t, notify } = useApp()
  const { data: rooms } = usePoll('/api/classrooms?source=real')
  const [form, setForm] = useState({ device_name: b.device_name, classroom_id: b.classroom_id ?? '', mode: b.mode || 'observe', active_w: '', display_off_w: '', suspend_w: '' })
  const [token, setToken] = useState(null)
  const save = async () => {
    const body = { ...form, classroom_id: form.classroom_id === '' ? null : Number(form.classroom_id) }
    for (const k of ['active_w', 'display_off_w', 'suspend_w']) body[k] = body[k] === '' ? null : Number(body[k])
    try { await api(`/api/boards/${b.id}`, { method: 'PUT', body }); onSaved() } catch (e) { notify(e.message, 'error') }
  }
  return (
    <div className="space-y-3 rounded-2xl border border-slate-200 p-4 dark:border-white/10">
      <h4 className="text-sm font-semibold">{t('boards.config')}</h4>
      <div className="grid grid-cols-2 gap-3">
        <Field label={t('boards.device')}><Input value={form.device_name} onChange={(e) => setForm({ ...form, device_name: e.target.value })} /></Field>
        <Field label={t('boards.classroom')}><Select value={form.classroom_id} onChange={(e) => setForm({ ...form, classroom_id: e.target.value })}>
          <option value="">—</option>{(rooms || []).map((r) => <option key={r.id} value={r.id}>{r.name}</option>)}</Select></Field>
        <Field label={t('boards.mode')}><Select value={form.mode} onChange={(e) => setForm({ ...form, mode: e.target.value })}>
          {['observe', 'display_only', 'full'].map((m) => <option key={m} value={m}>{t(`boards.${m}`)}</option>)}</Select></Field>
        <Field label={`${t('calc.active')}`}><Input type="number" placeholder="200" value={form.active_w} onChange={(e) => setForm({ ...form, active_w: e.target.value })} /></Field>
      </div>
      <div className="flex flex-wrap gap-2">
        <Button onClick={save}>{t('common.save')}</Button>
        <Button variant="outline" icon={KeyRound} onClick={async () => setToken((await api(`/api/boards/${b.id}/token`, { method: 'POST' })).token)}>{t('boards.newToken')}</Button>
        <Button variant="danger" icon={Trash2} onClick={async () => { if (confirm(t('common.confirmDelete'))) { await api(`/api/boards/${b.id}`, { method: 'DELETE' }); onDeleted() } }}>{t('common.delete')}</Button>
      </div>
      {token && <div className="rounded-xl bg-amber-50 p-3 text-xs text-amber-900 dark:bg-amber-500/10 dark:text-amber-200">{t('boards.token')}<code className="mt-1 block break-all font-mono">{token}</code></div>}
    </div>
  )
}

function AddBoard({ open, onClose }) {
  const { t } = useApp()
  const { data: rooms } = usePoll(open ? '/api/classrooms?source=real' : null)
  const [form, setForm] = useState({ device_name: '', classroom_id: '', mode: 'observe', model: '' })
  const [result, setResult] = useState(null)
  const [error, setError] = useState(null)
  const submit = async () => {
    try {
      setResult(await api('/api/boards', { method: 'POST', body: { ...form, classroom_id: form.classroom_id === '' ? null : Number(form.classroom_id) } }))
      setError(null)
    } catch (e) { setError(e) }
  }
  const close = () => { setResult(null); setForm({ device_name: '', classroom_id: '', mode: 'observe', model: '' }); onClose() }
  return (
    <Modal open={open} onClose={close} title={t('boards.addBoard')}>
      {result ? (
        <div className="space-y-3 text-sm">
          <p>{t('boards.token')}</p>
          <pre className="whitespace-pre-wrap break-all rounded-xl bg-navy-950 p-3 font-mono text-xs text-emerald-300">{`[agent]\nboard_id = "${result.id}"\ntoken = "${result.token}"\nserver_url = "${window.location.origin}"\nmode = "${form.mode}"`}</pre>
          <Button onClick={close}>{t('common.close')}</Button>
        </div>
      ) : (
        <div className="space-y-3">
          <Field label={t('boards.device')}><Input value={form.device_name} onChange={(e) => setForm({ ...form, device_name: e.target.value })} placeholder="ETAP 9-A" /></Field>
          <Field label={t('boards.classroom')}><Select value={form.classroom_id} onChange={(e) => setForm({ ...form, classroom_id: e.target.value })}>
            <option value="">—</option>{(rooms || []).map((r) => <option key={r.id} value={r.id}>{r.name}</option>)}</Select></Field>
          <Field label={t('boards.mode')}><Select value={form.mode} onChange={(e) => setForm({ ...form, mode: e.target.value })}>
            {['observe', 'display_only', 'full'].map((m) => <option key={m} value={m}>{t(`boards.${m}`)}</option>)}</Select></Field>
          <ErrorBox error={error} />
          <Button onClick={submit} disabled={!form.device_name}>{t('common.add')}</Button>
        </div>
      )}
    </Modal>
  )
}
