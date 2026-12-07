import { useEffect, useState } from 'react'
import { BellRing, CalendarX2, Clapperboard, Coffee, FastForward, Hand, Loader2, Pause, Play, PowerOff, RotateCcw, Square, Sunset,
  TriangleAlert, Wand2 } from 'lucide-react'
import { api } from '../lib/api'
import { useApp, usePoll } from '../lib/store'
import { num, time, WEEKDAYS } from '../lib/format'
import { BoardCard, TeacherControls } from '../components/BoardCard'
import { AnimatedNumber, Button, Card, DataBadge, Segmented } from '../components/ui'

const SPEEDS = [60, 180, 600, 1200]

export default function Demo() {
  const { t, lang, can, notify, setSource, source } = useApp()
  const { data: st, setData, reload } = usePoll('/api/sim/state', 1000)
  const { data: sum } = usePoll('/api/dashboard/summary?source=demo', 2000)
  const [sel, setSel] = useState(null)
  const [busy, setBusy] = useState(false)
  useEffect(() => { if (source !== 'demo') setSource('demo') }, [source, setSource])

  const control = async (action, extra = {}) => {
    setBusy(true)
    try {
      const r = await api('/api/sim/control', { method: 'POST', body: { action, ...extra } })
      setData(r.state || r)
    } catch (e) { notify(e.message, 'error') } finally { setBusy(false) }
  }
  const event = async (kind, boardId) => {
    try { setData(await api('/api/sim/event', { method: 'POST', body: { kind, board_id: boardId } })) } catch (e) { notify(e.message, 'error') }
  }
  if (!st) return <div className="text-slate-500">{t('common.loading')}</div>
  const now = st.now ? new Date(st.now) : null
  const board = st.boards.find((b) => b.id === sel)
  const ev = (k) => t(`demo.ev.${k}`, k)

  return (
    <div className="space-y-6">
      {/* Clock + controls */}
      <div className="relative overflow-hidden rounded-[2rem] bg-gradient-to-br from-navy-900 via-navy-800 to-emerald-900 p-6 text-white shadow-xl">
        <div className="pointer-events-none absolute -right-10 -top-16 h-64 w-64 rounded-full bg-emerald-400/20 blur-3xl" />
        <div className="relative flex flex-wrap items-center gap-6">
          <div>
            <div className="text-xs uppercase tracking-widest text-teal-300">{t('demo.clock')}</div>
            <div className="font-mono text-5xl font-bold tabular-nums">{now ? time(st.now, lang) : '--:--'}</div>
            <div className="text-sm text-slate-300">{now ? `${WEEKDAYS[lang][(now.getDay() + 6) % 7]} · ${now.toLocaleDateString(lang === 'en' ? 'en-GB' : 'tr-TR')}` : ''}</div>
          </div>
          <div className="grid grid-cols-3 gap-3 text-center">
            <Mini label={t('status.active')} value={sum?.boards.active} color="text-green-300" />
            <Mini label={t('status.sleep')} value={sum?.boards.sleep} color="text-blue-300" />
            <Mini label={t('dash.today')} value={sum ? <AnimatedNumber value={sum.today.kwh} format={(v) => `${num(v, lang, 2)} kWh`} /> : '—'} color="text-emerald-300" />
          </div>
          <div className="ml-auto flex flex-wrap items-center gap-2">
            <span className={`rounded-full px-3 py-1 text-xs font-semibold ${st.running ? 'bg-emerald-400/20 text-emerald-200' : 'bg-white/10 text-slate-300'}`}>{st.running ? `● ${t('demo.running')}` : t('demo.paused')}</span>
            {st.running
              ? <Button variant="outline" className="!border-white/20 !bg-white/10 !text-white" icon={Pause} onClick={() => control('pause')}>{t('demo.pause')}</Button>
              : <Button icon={Play} onClick={() => control('start')} disabled={busy}>{t('demo.start')}</Button>}
            <div className="rounded-xl bg-white/10 p-1">
              <Segmented value={st.speed} onChange={(v) => control('speed', { speed: v })} options={SPEEDS.map((s) => ({ value: s, label: `${s / 60}×` }))} />
            </div>
            <Button variant="outline" className="!border-white/20 !bg-white/10 !text-white" icon={FastForward} onClick={() => control('forward', { minutes: 10 })}>+10 {t('common.minutes')}</Button>
            {can('admin') && <Button variant="outline" className="!border-white/20 !bg-white/10 !text-white" icon={busy ? Loader2 : RotateCcw} disabled={busy}
              onClick={() => { if (confirm(t('demo.reset') + '?')) control('reset') }}>{busy ? t('demo.resetting') : t('demo.reset')}</Button>}
          </div>
        </div>
        <p className="relative mt-3 text-xs text-teal-200/80">🛡️ {t('demo.safe')} · <span className="text-slate-300">{t('demo.speed')}: 1 sn = {st.speed / 60} {t('common.minutes')}</span>
          {st.model?.active && <> · 🧠 {st.model.version}</>}</p>
      </div>

      {!st.boards.length && (
        <Card><div className="flex flex-col items-center gap-3 py-8 text-center">
          <p className="text-slate-500">{busy ? t('demo.resetting') : t('demo.selectBoard')}</p>
          <Button size="lg" icon={busy ? Loader2 : Play} disabled={busy} onClick={() => control('start')}>{t('demo.start')}</Button>
        </div></Card>
      )}

      <div className="grid gap-6 2xl:grid-cols-[1fr_380px]">
        <div className="space-y-6">
          <Card title={t('demo.school')} badge={<DataBadge label="demo" />}>
            <div className="grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-6">
              <Button size="lg" icon={BellRing} onClick={() => event('lesson_start')}>{t('demo.lesson_start')}</Button>
              <Button size="lg" variant="teal" icon={Square} onClick={() => event('lesson_end')}>{t('demo.lesson_end')}</Button>
              <Button size="lg" variant="warn" icon={Coffee} onClick={() => event('break')}>{t('demo.break')}</Button>
              <Button size="lg" variant="outline" icon={CalendarX2} onClick={() => event('free_period', sel)}>{t('demo.free_period')}</Button>
              <Button size="lg" variant="navy" icon={Sunset} onClick={() => event('end_of_day')}>{t('demo.end_of_day')}</Button>
              <Button size="lg" variant="outline" icon={FastForward} onClick={() => event('next_day')}>{t('demo.next_day')}</Button>
            </div>
            <label className="mt-3 flex items-center gap-2 text-sm text-slate-600 dark:text-slate-300">
              <input type="checkbox" checked={st.auto_activity} onChange={() => event('auto_activity')} /> <Wand2 size={14} /> {t('demo.auto')}
            </label>
          </Card>
          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            {st.boards.map((b) => <BoardCard key={b.id} b={b} selected={b.id === sel} onClick={() => setSel(b.id === sel ? null : b.id)} compact />)}
          </div>
        </div>

        <div className="space-y-6">
          <Card title={board ? `${t('demo.board')}: ${board.classroom}` : t('demo.board')} subtitle={!board ? t('demo.selectBoard') : undefined}>
            {board ? (
              <div className="space-y-4">
                <div className="grid grid-cols-2 gap-2">
                  <Button size="lg" icon={Hand} onClick={() => event('touch', board.id)}>{t('demo.touch')}</Button>
                  {board.media
                    ? <Button size="lg" variant="outline" icon={Square} onClick={() => event('video_stop', board.id)}>{t('demo.video_stop')}</Button>
                    : <Button size="lg" variant="teal" icon={Clapperboard} onClick={() => event('video_start', board.id)}>{t('demo.video_start')}</Button>}
                  <Button variant="outline" icon={PowerOff} onClick={() => event('toggle_offline', board.id)}>{t('demo.toggle_offline')}</Button>
                  <Button variant="outline" icon={TriangleAlert} onClick={() => event('toggle_error', board.id)}>{t('demo.toggle_error')}</Button>
                </div>
                <h4 className="text-sm font-semibold">{t('boards.teacher')}</h4>
                <TeacherControls board={board} onDone={(r) => r.state && setData(r.state)} />
                {board.decision?.reasons?.length > 0 && (
                  <ul className="space-y-1 text-xs">{board.decision.reasons.map((r, i) => <li key={i} className="rounded-lg bg-slate-50 px-2 py-1.5 dark:bg-white/5">{r[lang]}</li>)}</ul>
                )}
              </div>
            ) : <p className="text-sm text-slate-500">👆</p>}
          </Card>
          <Card title={t('demo.log')}>
            <ul className="max-h-[420px] space-y-1.5 overflow-y-auto text-sm">
              {st.events.map((e, i) => (
                <li key={i} className="flex gap-2 animate-rise">
                  <span className="font-mono text-xs text-slate-400">{time(e.time, lang)}</span>
                  <span><b>{e.classroom || '🏫'}</b> {ev(e.kind)}{e.mode ? ` (${e.mode})` : ''}{e.by ? ` · ${t(`demo.by.${e.by}`, e.by)}` : ''}{e.command ? ` · ${t(`cmd.${e.command}`, e.command)}` : ''}</span>
                </li>
              ))}
              {!st.events.length && <li className="text-slate-500">—</li>}
            </ul>
          </Card>
        </div>
      </div>
    </div>
  )
}

function Mini({ label, value, color }) {
  return <div className="rounded-2xl bg-white/10 px-4 py-2"><div className={`text-2xl font-bold tabular-nums ${color}`}>{value ?? '—'}</div><div className="text-xs text-slate-300">{label}</div></div>
}
