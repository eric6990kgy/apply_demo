import { useEffect, useRef, useState } from 'react'
import { AnswerCard, followUps, marksFor } from './AnswerCard'
import { api } from './api'
import type { Answer, Citation, Corpus, EventItem, Series } from './api'
import { DateBar, slash } from './DateBar'
import { Opening } from './Opening'
import { SourcePanel } from './SourcePanel'
import type { Theme } from './theme'
import { reducedMotion, Segmented, useMedia } from './ui'

const TODAY = new Date().toISOString().slice(0, 10)
const MAX_DATE = TODAY > '2026-12-31' ? '2026-12-31' : TODAY

const MORE = ['最新一季 EPS 是多少？', 'Q3 毛利率為什麼下滑？', '研華的減碳目標是什麼？', 'What drove growth in North America in Q3 2026?']

type Turn = { q: string; asOf: string; a?: Answer; error?: string }

type Props = { theme: Theme; setTheme: (t: Theme) => void }

export default function App({ theme, setTheme }: Props) {
  const mobile = useMedia('(max-width: 860px)')

  const [asOf, setAsOf] = useState(MAX_DATE)
  const [events, setEvents] = useState<EventItem[]>([])
  const [series, setSeries] = useState<Series | null>(null)
  const [corpus, setCorpus] = useState<Corpus | null>(null)
  const [turns, setTurns] = useState<Turn[]>([])
  const [input, setInput] = useState('')
  const [busy, setBusy] = useState(false)
  const [source, setSource] = useState<{ c: Citation; asOf: string; marks: string[] } | null>(null)
  const [tlOpen, setTlOpen] = useState(false)
  const lastRef = useRef<HTMLDivElement>(null)
  const session = useRef(0)

  // 圖表一次取到最新，拖動日期時才不會每一格都等伺服器；遮蔽由 Ledger 依日期處理
  useEffect(() => { api.series(MAX_DATE).then(setSeries).catch(() => setSeries(null)) }, [])
  useEffect(() => { api.timeline().then(setEvents).catch(() => setEvents([])) }, [])
  useEffect(() => {
    let live = true
    api.corpus(asOf).then(c => live && setCorpus(c)).catch(() => live && setCorpus(null))
    return () => { live = false }
  }, [asOf])
  useEffect(() => {
    if (turns.length) lastRef.current?.scrollIntoView({ behavior: reducedMotion() ? 'auto' : 'smooth', block: 'start' })
  }, [turns])

  const last = turns.at(-1)

  async function ask(q: string, date = asOf) {
    const question = q.trim()
    if (!question || busy) return
    const id = session.current
    setInput('')
    setBusy(true)
    setAsOf(date)
    setTlOpen(false)
    const idx = turns.length
    const done = (patch: Partial<Turn>) => { if (session.current === id) setTurns(t => t.map((x, i) => (i === idx ? { ...x, ...patch } : x))) }
    setTurns(t => [...t, { q: question, asOf: date }])
    try {
      const a = await api.ask(question, date, last?.a?.interpreted ?? last?.q)
      done({ a })
      if (session.current === id && !mobile) setSource(a.citations[0] ? { c: a.citations[0], asOf: date, marks: marksFor(a, a.citations[0]) } : null)
    } catch (e) {
      done({ error: String(e) })
    } finally {
      if (session.current === id) setBusy(false)
    }
  }

  function reset() {
    session.current++
    setTurns([]); setSource(null); setBusy(false); setInput(''); setAsOf(MAX_DATE)
  }

  const again = last?.a?.interpreted ?? last?.q ?? ''
  const suggested = last?.a ? followUps(last.a).filter(s => s !== last.q) : []
  const chips = suggested.length ? suggested : MORE.filter(q => q !== last?.q)

  return (
    <div className="app">
      <header className="top">
        <svg width="30" height="38" viewBox="0 0 30 38" aria-hidden="true">
          <rect width="30" height="32" fill="var(--neon)" />
          <rect x="6" y="8" width="18" height="4" fill="var(--on-neon)" />
          <rect x="6" y="16" width="11" height="4" fill="var(--on-neon)" />
          <rect x="6" y="28" width="6" height="10" fill="var(--signal)" />
        </svg>
        <h1>研華 IR 問答</h1>
        <div className="actions">
          {turns.length > 0 && <button type="button" className="ghost" onClick={reset}>新對話</button>}
          <a className="ghost" href="#admin">後台</a>
          <Segmented label="顯示模式" value={theme} onChange={setTheme}
            options={[{ value: 'dark', label: '深', aria: '深色模式' }, { value: 'light', label: '淺', aria: '淺色模式' }]} />
        </div>
      </header>

      {turns.length > 0 && <DateBar series={series} events={events} asOf={asOf} onChange={setAsOf} corpus={corpus} maxDate={MAX_DATE}
        mobile={mobile} open={tlOpen} setOpen={setTlOpen} />}

      <main className={`body ${source && !mobile ? 'with-source' : ''}`}>
        <section className="chat" aria-label="問答">
          <div className="scroll">
            {turns.length === 0 && (
              <Opening series={series} events={events} asOf={asOf} onChange={setAsOf} maxDate={MAX_DATE} corpus={corpus} onAsk={ask} />
            )}
            <div aria-live="polite">
              {turns.map((t, i) => (
                <div key={i} className="turn" ref={i === turns.length - 1 ? lastRef : undefined}>
                  <div className="q"><span>{t.q}</span><em>截至 {slash(t.asOf)}</em></div>
                  {t.error && (
                    <div className="a">
                      <div className="tag">沒有連上伺服器</div>
                      <p>這題沒有送出成功，請再試一次。若持續發生，請確認後端已啟動。</p>
                      <button type="button" className="ghost" disabled={busy} onClick={() => ask(t.q, t.asOf)}>再試一次</button>
                    </div>
                  )}
                  {!t.a && !t.error && <div className="a loading">正在查資料，需要讀文件的問題約 5 到 15 秒<i aria-hidden="true" /></div>}
                  {t.a && <AnswerCard a={t.a} onSource={c => setSource({ c, asOf: t.asOf, marks: t.a ? marksFor(t.a, c) : [] })} active={source?.c} />}
                </div>
              ))}
            </div>
          </div>

          <div className="composer">
            {last && !busy && (last.asOf !== asOf ? (
              <div className="redo">
                <span>日期改成 {slash(asOf)} 了</span>
                <button type="button" onClick={() => ask(again)}>用這天重問「{again}」</button>
              </div>
            ) : (
              <div className="nexts" role="group" aria-label="建議問題">
                {chips.map(s => <button key={s} type="button" onClick={() => ask(s)}>{s}</button>)}
              </div>
            ))}
            <form onSubmit={e => { e.preventDefault(); ask(input) }}>
              <input value={input} onChange={e => setInput(e.target.value)} aria-label="輸入問題" enterKeyHint="send" autoComplete="off"
                placeholder={last ? '繼續追問，或問新的問題' : '輸入問題，中英文都可以'} />
              <button type="submit" className="send" aria-label="送出" disabled={busy || !input.trim()}>↵</button>
            </form>
            <p className="legal">依研華公開 IR 資料整理，不構成投資建議。請勿輸入個人資料。</p>
          </div>
        </section>

        {source && <SourcePanel key={source.c.doc_id + source.c.page + source.asOf} c={source.c} asOf={source.asOf} marks={source.marks} mobile={mobile} onClose={() => setSource(null)} />}
      </main>
    </div>
  )
}
