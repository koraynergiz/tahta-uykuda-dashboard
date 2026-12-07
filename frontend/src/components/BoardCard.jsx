import { Clapperboard, Clock3, Moon, Pause, Play, PlayCircle, ShieldCheck, Sun, Timer, TriangleAlert, Zap } from 'lucide-react'
import { api } from '../lib/api'
import { useApp } from '../lib/store'
import { num, pct, time } from '../lib/format'
import { Button, STATUS, StatusPill } from './ui'

// One smartboard tile: classroom, status, current/next lesson, power, AI reason.
export function BoardCard({ b, selected, onClick, compact = false }) {
  const { t, lang } = useApp()
  const s = STATUS[b.status] || STATUS.offline
  const asleep = b.status === 'sleep'
  const reason = b.decision?.reasons?.[0]?.[lang]
  return (
    <button onClick={onClick} className={`group relative w-full overflow-hidden rounded-3xl border bg-white p-4 text-left transition hover:-translate-y-0.5 hover:shadow-lg dark:bg-navy-900/70 ${selected ? 'border-emerald-500 ring-2 ring-emerald-500/40' : 'border-slate-200 dark:border-white/10'}`}>
      <div className={`absolute inset-x-0 top-0 h-1 ${s.bg}`} />
      <div className="flex items-start justify-between gap-2">
        <div>
          <div className="text-lg font-bold">{b.classroom}</div>
          <div className="text-xs text-slate-500">{b.device_name}</div>
        </div>
        <StatusPill status={b.status} />
      </div>
      {/* Mini smartboard screen */}
      <div className={`relative my-3 flex h-20 items-center justify-center rounded-2xl transition-colors duration-700 ${asleep ? 'bg-navy-950' : b.status === 'offline' ? 'bg-slate-300 dark:bg-slate-700' : 'bg-gradient-to-br from-emerald-400/80 to-teal-500/80'}`}>
        {asleep && <Moon className="animate-breathe text-blue-300" size={30} />}
        {b.status === 'active' && (b.media ? <Clapperboard className="text-white" size={28} /> : <Sun className="text-white/90" size={28} />)}
        {b.status === 'countdown' && <span className="flex items-center gap-1 text-sm font-semibold text-white"><Timer size={18} className="animate-pulse" />{t('status.countdown')}</span>}
        {b.status === 'override' && <ShieldCheck className="text-white" size={28} />}
        {b.status === 'error' && <TriangleAlert className="text-white" size={28} />}
        {b.power_state === 'suspend' && <span className="absolute bottom-1 right-2 text-[10px] uppercase tracking-wider text-blue-300">suspend</span>}
      </div>
      <dl className="grid grid-cols-2 gap-x-3 gap-y-1 text-xs">
        <dt className="text-slate-500">{t('boards.current')}</dt>
        <dd className="truncate font-medium">{b.current_period ? `${t(`phase.${b.phase}`)}${b.current_period.subject ? ' · ' + b.current_period.subject : ''}` : t(`phase.${b.phase}`, b.phase)}</dd>
        <dt className="text-slate-500">{t('boards.next')}</dt>
        <dd className="font-medium">{b.next_lesson ? time(b.next_lesson, lang) : '—'}</dd>
        {!compact && <>
          <dt className="text-slate-500">{t('boards.lastTouch')}</dt><dd className="font-medium">{time(b.last_interaction, lang)}</dd>
          <dt className="text-slate-500">{t('boards.power')}</dt><dd className="flex items-center gap-1 font-medium"><Zap size={11} />{b.watts != null ? `${num(b.watts, lang, 0)} W` : '—'}</dd>
          {asleep && <><dt className="text-slate-500">{t('boards.sleepFor')}</dt><dd className="font-medium">{b.sleep_minutes} {t('common.minutes')}</dd></>}
          <dt className="text-slate-500">{t('boards.confidence')}</dt><dd className="font-medium">{b.decision?.confidence != null ? pct(b.decision.confidence, lang, 0) : '—'}</dd>
        </>}
      </dl>
      {reason && <p className="mt-2 line-clamp-2 text-xs text-slate-600 dark:text-slate-300" title={reason}>💡 {reason}</p>}
    </button>
  )
}

// Teacher Mode buttons. Manual commands always override the AI.
export function TeacherControls({ board, onDone }) {
  const { t, notify, can } = useApp()
  const send = async (kind, minutes) => {
    try {
      const r = await api(`/api/boards/${board.id}/command`, { method: 'POST', body: { kind, minutes } })
      notify(r.queued ? t('cmd.queued') : `${board.classroom}: ${t(`cmd.${kind}`)}`)
      onDone?.(r)
    } catch (e) { notify(e.message, 'error') }
  }
  if (!can('teacher')) return null
  const btn = (kind, variant, Icon) => <Button key={kind} variant={variant} icon={Icon} onClick={() => send(kind)} className="w-full">{t(`cmd.${kind}`)}</Button>
  return (
    <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
      {btn('keep_awake', 'primary', Sun)}
      {btn('until_lesson_end', 'primary', Clock3)}
      {btn('pause_15', 'teal', Pause)}
      {btn('pause_30', 'teal', Pause)}
      {btn('pause_60', 'teal', Pause)}
      {btn('sleep_now', 'navy', Moon)}
      {btn('wake', 'outline', PlayCircle)}
      {btn('resume', 'outline', Play)}
      {btn('report_wrong', 'warn', TriangleAlert)}
    </div>
  )
}
