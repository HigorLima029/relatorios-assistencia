export const iso = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
export const diasAtras = (n: number) => { const d = new Date(); d.setDate(d.getDate() - n); return iso(d) }
/** "2026-12-28T09:10:00..." -> "28/12 09:10" */
export const diaHora = (t: string) => `${t.slice(8, 10)}/${t.slice(5, 7)} ${t.slice(11, 16)}`
export const dia = (t: string) => `${t.slice(8, 10)}/${t.slice(5, 7)}`
export function tempo(s: number | null): string {
  if (s === null) return '—'
  if (s > 0 && s < 60) return 'menos de 1 min'
  const m = Math.round(s / 60)
  return m < 60 ? `${m} min` : `${Math.floor(m / 60)}h${String(m % 60).padStart(2, '0')}`
}
