// Chart helpers. Palette validated for colour-vision deficiency in light and dark mode
// (dataviz validator: lightness band, chroma, CVD ΔE, contrast all PASS).
import { useState } from 'react'
import { BarChart3, Table2 } from 'lucide-react'
import { useApp } from '../lib/store'
import { Card } from './ui'

const SERIES = {
  light: ['#059669', '#4f46e5', '#d97706', '#0891b2'],
  dark: ['#10b981', '#818cf8', '#d97706', '#0891b2'],
}

export function useChartTheme() {
  const { theme } = useApp()
  const dark = theme === 'dark'
  return {
    series: SERIES[dark ? 'dark' : 'light'],
    grid: dark ? 'rgba(255,255,255,0.07)' : '#eef2f7',
    axis: dark ? '#94a3b8' : '#64748b',
    surface: dark ? '#0e2547' : '#ffffff',
    neutral: dark ? '#475569' : '#cbd5e1',
    tooltip: {
      contentStyle: { background: dark ? '#0b1f3a' : '#fff', border: `1px solid ${dark ? '#1e3a5f' : '#e2e8f0'}`, borderRadius: 12,
        fontSize: 12, color: dark ? '#e2e8f0' : '#0f172a', boxShadow: '0 8px 24px rgba(0,0,0,.12)' },
      itemStyle: { color: dark ? '#e2e8f0' : '#0f172a' },
      labelStyle: { color: dark ? '#94a3b8' : '#64748b', marginBottom: 4 },
      cursor: { stroke: dark ? '#475569' : '#cbd5e1', strokeWidth: 1, fill: dark ? 'rgba(255,255,255,.04)' : 'rgba(15,23,42,.04)' },
    },
    axisProps: { tick: { fill: dark ? '#94a3b8' : '#64748b', fontSize: 11 }, tickLine: false, axisLine: false },
  }
}

// A card holding a chart, with a "table" toggle so data is never colour/visual-only.
export function ChartCard({ title, subtitle, badge, rows, columns, children, height = 260, actions }) {
  const { t } = useApp()
  const [table, setTable] = useState(false)
  return (
    <Card title={title} subtitle={subtitle} badge={badge} actions={<>
      {actions}
      {rows && (
        <button onClick={() => setTable(!table)} className="inline-flex items-center gap-1 rounded-lg px-2 py-1 text-xs text-slate-500 hover:bg-slate-100 dark:hover:bg-white/10"
          aria-pressed={table}>{table ? <BarChart3 size={14} /> : <Table2 size={14} />}{table ? t('common.chart') : t('common.table')}</button>
      )}
    </>}>
      {table && rows ? (
        <div className="max-h-[320px] overflow-auto">
          <table className="w-full text-left text-sm">
            <thead className="sticky top-0 bg-white text-xs uppercase text-slate-500 dark:bg-navy-900"><tr>{columns.map((c) => <th key={c.key} className="py-2 pr-4">{c.label}</th>)}</tr></thead>
            <tbody>{rows.map((r, i) => <tr key={i} className="border-t border-slate-100 dark:border-white/5">{columns.map((c) => <td key={c.key} className="py-1.5 pr-4 tabular-nums">{c.fmt ? c.fmt(r[c.key], r) : r[c.key]}</td>)}</tr>)}</tbody>
          </table>
        </div>
      ) : <div style={{ height }}>{children}</div>}
    </Card>
  )
}

export function Legend({ items }) {
  return (
    <div className="mb-2 flex flex-wrap gap-4 text-xs text-slate-600 dark:text-slate-300">
      {items.map((i) => (
        <span key={i.label} className="inline-flex items-center gap-1.5">
          <span className="inline-block h-2.5 w-2.5 rounded-sm" style={{ background: i.color, opacity: i.dashed ? 0.6 : 1 }} />{i.label}
        </span>
      ))}
    </div>
  )
}
