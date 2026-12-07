import { useState } from 'react'
import { LogIn } from 'lucide-react'
import { api } from '../lib/api'
import { useApp } from '../lib/store'
import { Button, ErrorBox, Field, Input, Logo, Segmented, ThemeIcon } from '../components/ui'

export default function Login() {
  const { t, login, lang, setLang, theme, setTheme } = useApp()
  const [form, setForm] = useState({ username: 'admin', password: '' })
  const [error, setError] = useState(null)
  const [busy, setBusy] = useState(false)
  const submit = async (e) => {
    e.preventDefault(); setBusy(true); setError(null)
    try { login(await api('/api/auth/login', { method: 'POST', body: form })) } catch (err) { setError(err) } finally { setBusy(false) }
  }
  return (
    <div className="flex min-h-screen items-center justify-center bg-gradient-to-br from-navy-950 via-navy-900 to-emerald-950 p-4">
      <div className="absolute right-4 top-4 flex gap-2">
        <Segmented value={lang} onChange={setLang} options={[{ value: 'tr', label: 'TR' }, { value: 'en', label: 'EN' }]} />
        <button className="rounded-xl bg-white/10 p-2.5 text-white" onClick={() => setTheme(theme === 'dark' ? 'light' : 'dark')}><ThemeIcon theme={theme} /></button>
      </div>
      <form onSubmit={submit} className="w-full max-w-md rounded-[2rem] bg-white p-8 shadow-2xl animate-rise dark:bg-navy-900">
        <div className="mb-6 flex flex-col items-center text-center">
          <div className="animate-breathe"><Logo size={84} /></div>
          <h1 className="mt-3 text-3xl font-extrabold tracking-tight text-navy-900 dark:text-white">Tahta Uykuda</h1>
          <p className="mt-1 text-sm font-medium text-teal-600 dark:text-teal-300">{t('slogan')}</p>
        </div>
        <h2 className="mb-4 text-base font-semibold">{t('login.title')}</h2>
        <div className="space-y-4">
          <Field label={t('login.username')}><Input autoComplete="username" value={form.username} onChange={(e) => setForm({ ...form, username: e.target.value })} /></Field>
          <Field label={t('login.password')}><Input type="password" autoComplete="current-password" value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} autoFocus /></Field>
          <ErrorBox error={error} />
          <Button type="submit" size="lg" icon={LogIn} className="w-full" disabled={busy}>{t('login.submit')}</Button>
          <p className="text-xs text-slate-500">{t('login.hint')}</p>
        </div>
      </form>
    </div>
  )
}
