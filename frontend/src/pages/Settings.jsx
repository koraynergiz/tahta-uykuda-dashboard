import { useEffect, useState } from 'react'
import { Cpu, KeyRound, Lock, RotateCcw, ShieldCheck, Trash2, UserPlus } from 'lucide-react'
import { api } from '../lib/api'
import { useApp, usePoll } from '../lib/store'
import { dateTime } from '../lib/format'
import { Button, Card, ErrorBox, Field, Input, Segmented, Select } from '../components/ui'

const NUM_SECTIONS = ['energy', 'policy', 'ml']

export default function Settings() {
  const { t, lang, setLang, theme, setTheme, can, notify } = useApp()
  const { data, reload } = usePoll('/api/settings')
  const [draft, setDraft] = useState(null)
  useEffect(() => { if (data) setDraft(JSON.parse(JSON.stringify(data))) }, [data])
  const admin = can('admin')
  const save = async (section) => {
    try { await api('/api/settings', { method: 'PUT', body: { [section]: draft[section] } }); notify(t('common.saved')); reload() } catch (e) { notify(e.message, 'error') }
  }
  if (!draft) return <div className="text-slate-500">{t('common.loading')}</div>
  const set = (s, k, v) => setDraft({ ...draft, [s]: { ...draft[s], [k]: v } })

  return (
    <div className="space-y-6">
      <div className="grid gap-6 lg:grid-cols-2">
        <Card title={t('set.general')}>
          <div className="flex flex-wrap gap-6">
            <Field label={t('set.language')}><Segmented value={lang} onChange={setLang} options={[{ value: 'tr', label: 'Türkçe' }, { value: 'en', label: 'English' }]} /></Field>
            <Field label={t('set.theme')}><Segmented value={theme} onChange={setTheme} options={[{ value: 'light', label: t('set.light') }, { value: 'dark', label: t('set.dark') }]} /></Field>
          </div>
          {admin && <div className="mt-4 grid grid-cols-2 gap-3">
            <Field label={`${t('sched.schoolHours')} – ${t('sched.start')}`}><Input type="time" value={draft.general.school_open} onChange={(e) => set('general', 'school_open', e.target.value)} /></Field>
            <Field label={`${t('sched.schoolHours')} – ${t('sched.end')}`}><Input type="time" value={draft.general.school_close} onChange={(e) => set('general', 'school_close', e.target.value)} /></Field>
            <Button onClick={() => save('general')}>{t('common.save')}</Button>
          </div>}
        </Card>
        <Card title={t('set.privacy')} badge={<ShieldCheck size={16} className="text-emerald-600" />}>
          <p className="text-sm text-slate-600 dark:text-slate-300">{t('set.privacyText')}</p>
          {admin && <div className="mt-4 flex flex-wrap items-end gap-3">
            <div className="w-48"><Field label={t('set.retention')}><Input type="number" min={7} value={draft.privacy.retention_days} onChange={(e) => set('privacy', 'retention_days', Number(e.target.value))} /></Field></div>
            <Button onClick={() => save('privacy')}>{t('common.save')}</Button>
            <Button variant="outline" icon={Trash2} onClick={async () => { const r = await api('/api/privacy/purge', { method: 'POST' }); notify(JSON.stringify(r)) }}>{t('set.purge')}</Button>
          </div>}
        </Card>
      </div>

      {NUM_SECTIONS.map((section) => (
        <Card key={section} title={t(`set.${section}`)} subtitle={!admin ? t('set.adminOnly') : undefined}
          actions={admin && <Button onClick={() => save(section)}>{t('common.save')}</Button>}>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            {Object.entries(draft[section]).map(([k, v]) => (
              <Field key={k} label={<span className="font-mono text-xs">{k}</span>} hint={section === 'energy' ? draft.factor_sources?.[k]?.[lang] : undefined}>
                <Input disabled={!admin} type={typeof v === 'number' ? 'number' : 'text'} step="any" value={v}
                  onChange={(e) => set(section, k, typeof v === 'number' ? Number(e.target.value) : e.target.value)} />
              </Field>
            ))}
          </div>
        </Card>
      ))}
      {admin && <Button variant="outline" icon={RotateCcw} onClick={async () => { if (confirm(t('set.reset') + '?')) { await api('/api/settings/reset', { method: 'POST' }); reload() } }}>{t('set.reset')}</Button>}

      <div className="grid gap-6 lg:grid-cols-2">
        {admin && <Users />}
        <Password />
      </div>
      {admin && <System />}
    </div>
  )
}

function Users() {
  const { t, notify, user } = useApp()
  const { data, reload } = usePoll('/api/users')
  const [f, setF] = useState({ username: '', password: '', role: 'teacher' })
  const add = async () => { try { await api('/api/users', { method: 'POST', body: f }); setF({ username: '', password: '', role: 'teacher' }); reload() } catch (e) { notify(e.message, 'error') } }
  return (
    <Card title={t('set.users')}>
      <ul className="mb-4 divide-y divide-slate-100 text-sm dark:divide-white/5">
        {(data || []).map((u) => <li key={u.id} className="flex items-center justify-between py-2"><span><b>{u.username}</b> · {t(`set.roles.${u.role}`)}</span>
          {u.username !== user.username && <button aria-label={t('common.delete')} className="text-rose-500" onClick={async () => { try { await api(`/api/users/${u.id}`, { method: 'DELETE' }); reload() } catch (e) { notify(e.message, 'error') } }}><Trash2 size={16} /></button>}</li>)}
      </ul>
      <div className="grid grid-cols-3 gap-2">
        <Input placeholder={t('login.username')} value={f.username} onChange={(e) => setF({ ...f, username: e.target.value })} />
        <Input type="password" placeholder={t('login.password')} value={f.password} onChange={(e) => setF({ ...f, password: e.target.value })} />
        <Select value={f.role} onChange={(e) => setF({ ...f, role: e.target.value })}>{['viewer', 'teacher', 'admin'].map((r) => <option key={r} value={r}>{t(`set.roles.${r}`)}</option>)}</Select>
      </div>
      <Button className="mt-3" icon={UserPlus} onClick={add} disabled={!f.username || f.password.length < 8}>{t('common.add')}</Button>
    </Card>
  )
}

function Password() {
  const { t, notify } = useApp()
  const [f, setF] = useState({ old_password: '', new_password: '' })
  const [error, setError] = useState(null)
  const save = async () => { try { await api('/api/auth/password', { method: 'POST', body: f }); setF({ old_password: '', new_password: '' }); setError(null); notify(t('common.saved')) } catch (e) { setError(e) } }
  return (
    <Card title={t('set.password')} badge={<Lock size={15} />}>
      <div className="space-y-3">
        <Field label={t('set.oldPw')}><Input type="password" value={f.old_password} onChange={(e) => setF({ ...f, old_password: e.target.value })} /></Field>
        <Field label={t('set.newPw')} hint="≥ 8"><Input type="password" value={f.new_password} onChange={(e) => setF({ ...f, new_password: e.target.value })} /></Field>
        <ErrorBox error={error} />
        <Button icon={KeyRound} onClick={save} disabled={f.new_password.length < 8}>{t('common.save')}</Button>
      </div>
    </Card>
  )
}

function System() {
  const { t, lang } = useApp()
  const { data: caps } = usePoll('/api/system/capabilities')
  const { data: audit } = usePoll('/api/system/audit')
  return (
    <div className="grid gap-6 lg:grid-cols-2">
      <Card title={t('set.system')} badge={<Cpu size={15} />}>
        {caps && <>
          <div className="mb-3 flex flex-wrap gap-2 text-xs">{['linux', 'display_off', 'suspend', 'rtc_wake'].map((k) => <span key={k} className={`rounded-full px-2 py-1 ${caps.summary[k] ? 'bg-emerald-50 text-emerald-700 dark:bg-emerald-500/10 dark:text-emerald-300' : 'bg-slate-100 text-slate-500 dark:bg-white/5'}`}>{caps.summary[k] ? '✓' : '✗'} {k}</span>)}</div>
          <ul className="list-disc space-y-1 pl-5 text-sm text-slate-600 dark:text-slate-300">{caps.summary.notes.map((n, i) => <li key={i}>{n}</li>)}</ul>
          <p className="mt-2 text-xs text-slate-500">{caps.os.pretty_name || caps.os.system} · {caps.os.kernel}</p>
        </>}
      </Card>
      <Card title={t('set.audit')}>
        <ul className="max-h-72 space-y-1 overflow-auto text-xs">
          {(audit || []).map((a) => <li key={a.id}><span className="text-slate-400">{dateTime(a.ts, lang)}</span> · <b>{a.actor}</b> · {a.action} <span className="text-slate-500">{a.detail}</span></li>)}
        </ul>
      </Card>
    </div>
  )
}
