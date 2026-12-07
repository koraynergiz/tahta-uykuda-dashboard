// Number and date formatting that follows the selected language.
export const locale = (lang) => (lang === 'en' ? 'en-GB' : 'tr-TR')

export function num(v, lang, digits = 1) {
  if (v === null || v === undefined || Number.isNaN(v)) return '—'
  return Number(v).toLocaleString(locale(lang), { maximumFractionDigits: digits, minimumFractionDigits: 0 })
}
export function pct(v, lang, digits = 1) {
  if (v === null || v === undefined) return '—'
  return (lang === 'en' ? '' : '%') + num(v * 100, lang, digits) + (lang === 'en' ? '%' : '')
}
export function time(iso, lang) {
  if (!iso) return '—'
  return new Date(iso).toLocaleTimeString(locale(lang), { hour: '2-digit', minute: '2-digit' })
}
export function dateTime(v, lang) {
  if (!v) return '—'
  const d = typeof v === 'number' ? new Date(v * 1000) : new Date(v)
  return d.toLocaleString(locale(lang), { day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit' })
}
export function shortDate(iso, lang) {
  return new Date(iso).toLocaleDateString(locale(lang), { day: '2-digit', month: 'short' })
}
export const WEEKDAYS = {
  tr: ['Pazartesi', 'Salı', 'Çarşamba', 'Perşembe', 'Cuma', 'Cumartesi', 'Pazar'],
  en: ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'],
}
export const WD_SHORT = { tr: ['Pzt', 'Sal', 'Çar', 'Per', 'Cum', 'Cmt', 'Paz'], en: ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'] }
