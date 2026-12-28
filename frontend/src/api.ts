export type EventItem = { date: string; type: string; title: string; doc_id: string }
export type Corpus = { as_of: string; documents: number; latest_quarter: string | null; latest_month: string | null }
export type Period = { period: string; released: string | null; value: number | null }
export type Series = { months: Period[]; quarters: Period[] }
export type Figure = { metric: string; label: string; period: string; period_label: string; value: number; unit: string; display: string }
export type Citation = { id: number; doc_id: string; title: string; page: number | null; published_at: string; doc_type: string }
export type Point = { text: string; citations: number[] }
export type Source = { doc_id: string; page: number; title: string; text: string }
export type Answer = {
  question: string; interpreted: string | null; cached: boolean; lang: 'zh' | 'en'; as_of: string; type: string; answer: string
  points: Point[]; figures: Figure[]; citations: Citation[]; refused: boolean; disclaimer: string
  refusal_reason: 'forecast' | 'advice' | 'undisclosed' | null; validated: boolean; reviewed: boolean | null
}

async function j<T>(res: Promise<Response>): Promise<T> {
  const r = await res
  if (!r.ok) throw new Error(`${r.status} ${r.statusText}`)
  return r.json() as Promise<T>
}

export const api = {
  timeline: () => j<EventItem[]>(fetch('/api/timeline')),
  corpus: (asOf: string) => j<Corpus>(fetch(`/api/corpus?as_of=${asOf}`)),
  series: (asOf: string) => j<Series>(fetch(`/api/series?as_of=${asOf}`)),
  ask: (question: string, asOf: string, previous?: string) =>
    j<Answer>(fetch('/api/ask', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ question, as_of: asOf, previous }),
    })),
  source: (c: Citation, asOf: string) => j<Source>(fetch(`/api/source/${c.doc_id}/${c.page}?as_of=${asOf}`)),
  fileUrl: (c: Citation, asOf: string) =>
    `/api/files/${c.doc_id}?as_of=${asOf}${c.page ? `#page=${c.page}` : ''}`,
}
