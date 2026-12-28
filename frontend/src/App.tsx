import { useEffect, useRef, useState } from 'react'
import { api } from './api'
import type { Answer, Citation, Corpus, EventItem, Source } from './api'
import { useTheme } from './theme'
import { Timeline } from './Timeline'

const TODAY = new Date().toISOString().slice(0, 10)
const MAX_DATE = TODAY > '2026-12-31' ? '2026-12-31' : TODAY

const SUGGESTED = [
  '最新一季 EPS 是多少？',
  '第三季毛利率是多少？',
  '上個月營收年增多少？',
  '今年配多少股利？',
  'Q3 毛利率為什麼下滑？',
  '研華的減碳目標是什麼？',
  'What drove growth in North America in Q3 2026?',
]

type Turn = { q: string; asOf: string; a?: Answer; error?: string }

export default function App() {
  const [theme, setTheme] = useTheme()
  const [asOf, setAsOf] = useState(MAX_DATE)
  const [events, setEvents] = useState<EventItem[]>([])
  const [corpus, setCorpus] = useState<Corpus | null>(null)
  const [turns, setTurns] = useState<Turn[]>([])
  const [input, setInput] = useState('')
  const [busy, setBusy] = useState(false)
  const [source, setSource] = useState<{ c: Citation; asOf: string } | null>(null)
  const endRef = useRef<HTMLDivElement>(null)

  useEffect(() => { api.timeline().then(setEvents).catch(() => setEvents([])) }, [])
  useEffect(() => { api.corpus(asOf).then(setCorpus).catch(() => setCorpus(null)) }, [asOf])
  useEffect(() => { if (turns.length) endRef.current?.scrollIntoView({ behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth', block: 'center' }) }, [turns])

  async function ask(q: string) {
    const question = q.trim()
    if (!question || busy) return
    setInput('')
    setBusy(true)
    const idx = turns.length
    setTurns(t => [...t, { q: question, asOf }])
    try {
      const last = turns.at(-1)
      const a = await api.ask(question, asOf, last?.a?.interpreted ?? last?.q)
      setTurns(t => t.map((x, i) => (i === idx ? { ...x, a } : x)))
      if (a.citations[0]) setSource({ c: a.citations[0], asOf })
    } catch (e) {
      setTurns(t => t.map((x, i) => (i === idx ? { ...x, error: String(e) } : x)))
    } finally {
      setBusy(false)
    }
  }

  const chips = (
    <div className="chips" role="group" aria-label="建議問題">
      {SUGGESTED.map(s => <button key={s} className="chip" onClick={() => ask(s)} disabled={busy}>{s}</button>)}
    </div>
  )

  return (
    <div className="app">
      <header className="top">
        <svg width="30" height="38" viewBox="0 0 30 38" aria-hidden="true">
          <rect width="30" height="32" fill="var(--neon)" />
          <rect x="6" y="8" width="18" height="4" fill="var(--on-neon)" />
          <rect x="6" y="16" width="11" height="4" fill="var(--on-neon)" />
          <rect x="6" y="28" width="6" height="10" fill="var(--signal)" />
        </svg>
        <h1>研華 IR AI Assistant</h1>
        <div className="status label"><i aria-hidden="true" />Prototype</div>
        <div className="src label">資料來源：研華官方 IR 公開資訊</div>
        <div className="switch" role="group" aria-label="顯示模式">
          <button aria-pressed={theme === 'dark'} aria-label="深色模式" onClick={() => setTheme('dark')}>DARK</button>
          <button aria-pressed={theme === 'light'} aria-label="淺色模式" onClick={() => setTheme('light')}>LIGHT</button>
        </div>
      </header>

      <Timeline events={events} asOf={asOf} onChange={setAsOf} corpus={corpus} maxDate={MAX_DATE} />

      <main className="body">
        <section className="chat">
          {turns.length === 0 && (
            <div className="empty">
              <h2><span>Pick a date.</span><span className="neon">Ask the record.</span></h2>
              <p>想了解研華的什麼？先選「資料截至」日期，再提問。回答只用當天以前公開的財報、法說會、新聞稿與年報，並附上出處頁碼。</p>
              {chips}
            </div>
          )}

          {turns.map((t, i) => (
            <div key={i} className="turn">
              <div className="q"><span>{t.q}</span><em>AS OF {t.asOf.replaceAll('-', '/')}</em></div>
              {t.error && <div className="a error">無法連線到後端：{t.error}</div>}
              {!t.a && !t.error && <div className="a loading" role="status">正在查資料<i aria-hidden="true" /></div>}
              {t.a && <AnswerCard a={t.a} onSource={c => setSource({ c, asOf: t.asOf })} active={source?.c} />}
            </div>
          ))}
          <div ref={endRef} />

          <div className="composer">
            {turns.length > 0 && chips}
            <form onSubmit={e => { e.preventDefault(); ask(input) }}>
              <input value={input} onChange={e => setInput(e.target.value)} aria-label="輸入問題" placeholder="例如：第二季營業利益率？（中英文皆可）" />
              <button type="submit" className="send" aria-label="送出" disabled={busy || !input.trim()}>↵</button>
            </form>
          </div>
        </section>

        <aside className={`source ${source ? 'filled' : ''}`}>
          <div className="label">Source — 來源原文</div>
          {source ? (
            <>
              <h3>{source.c.doc_type === 'monthly_revenue' ? source.c.title : <>{source.c.doc_id}<span className="neon">.pdf</span></>}</h3>
              <p className="meta">
                {source.c.doc_type !== 'monthly_revenue' && <>{source.c.title}<br /></>}
                公開日 {source.c.published_at.replaceAll('-', '/')}{source.c.page ? ` · 第 ${source.c.page} 頁` : ''}
              </p>
              {source.c.doc_type === 'monthly_revenue' ? (
                <div className="placeholder">月營收數字取自研華官網「每月營收報告」表格。</div>
              ) : (
                <SourceView key={source.c.doc_id + source.c.page + source.asOf} c={source.c} asOf={source.asOf} />
              )}
              <a className="open" href={api.fileUrl(source.c, source.asOf)} target="_blank" rel="noreferrer">在新分頁開啟原始檔 ↗</a>
            </>
          ) : (
            <div className="placeholder">點選回答下方的來源標籤，這裡會顯示原始文件的對應頁面，方便核對。</div>
          )}
        </aside>
      </main>
    </div>
  )
}

function SourceView({ c, asOf }: { c: Citation; asOf: string }) {
  const [tab, setTab] = useState<'pdf' | 'text'>('pdf')
  const [src, setSrc] = useState<Source | null>(null)
  const [failed, setFailed] = useState(false)
  useEffect(() => {
    if (tab === 'text' && !src && c.page) api.source(c, asOf).then(setSrc).catch(() => setFailed(true))
  }, [tab, src, c, asOf])
  return (
    <>
      <div className="switch" role="group" aria-label="來源顯示方式">
        <button aria-pressed={tab === 'pdf'} onClick={() => setTab('pdf')}>PDF 原檔</button>
        <button aria-pressed={tab === 'text'} onClick={() => setTab('text')}>AI 讀到的文字</button>
      </div>
      {tab === 'pdf'
        ? <iframe title="source" src={api.fileUrl(c, asOf)} />
        : <pre className="srctext">{failed ? '這一頁的文字無法載入，請改看 PDF 原檔。' : src?.text ?? '載入中…'}</pre>}
    </>
  )
}

const REFUSED_TITLE = {
  forecast: ['無法回答預測類問題', 'Forecasts are not available'],
  advice: ['無法提供投資建議', 'Investment advice is not available'],
  undisclosed: ['僅能回答已公開資訊', 'Public information only'],
}

// 不是正常回答的類型，用文字標籤說明，不靠顏色區分
const TYPE_TAG: Record<string, [string, string]> = {
  not_published: ['尚未公布', 'Not published yet'],
  not_found: ['查無資料', 'Not found'],
  out_of_scope: ['超出範圍', 'Out of scope'],
}

/** 把「7.15 元」拆成數字與單位，單位用 neon。 */
function Display({ text }: { text: string }) {
  const m = text.match(/^(.*\d)(\D*)$/)
  return <b>{m ? <>{m[1]}<em>{m[2].trim()}</em></> : text}</b>
}

function AnswerCard({ a, onSource, active }: { a: Answer; onSource: (c: Citation) => void; active?: Citation }) {
  return (
    <div className={`a ${a.type}`}>
      {a.figures.length > 0 && (
        <div className="figs">
          {a.figures.map(f => (
            <div key={f.metric + f.period} className="fig">
              <Display text={f.display} />
              <span>{f.label}<br />{f.period_label}</span>
            </div>
          ))}
        </div>
      )}
      {a.refused && <div className="tag">{REFUSED_TITLE[a.refusal_reason ?? 'undisclosed'][a.lang === 'zh' ? 0 : 1]}</div>}
      {TYPE_TAG[a.type] && <div className="tag">{TYPE_TAG[a.type][a.lang === 'zh' ? 0 : 1]}</div>}
      {a.interpreted && <div className="interp">{a.lang === 'zh' ? '理解為：' : 'Understood as: '}{a.interpreted}</div>}
      <p className={a.points.length ? 'lead' : ''}>{a.answer}</p>
      {a.points.length > 0 && (
        <ul className="points">
          {a.points.map((p, i) => (
            <li key={i}>
              {p.text}
              {p.citations.map(n => {
                const c = a.citations.find(x => x.id === n)
                return c && <button key={n} className="ref" title={`${c.title} p.${c.page}`} onClick={() => onSource(c)}>{n}</button>
              })}
            </li>
          ))}
        </ul>
      )}
      {a.citations.length > 0 && (
        <div className="cites">
          {a.citations.map(c => (
            <button key={c.doc_id + c.page} onClick={() => onSource(c)}
              className={active && active.doc_id === c.doc_id && active.page === c.page ? 'chip on' : 'chip'}>
              {a.points.length > 0 && <b>{c.id}</b>}{c.title}{c.page ? ` p.${c.page}` : ''}
            </button>
          ))}
        </div>
      )}
      <small>
        {a.lang === 'zh' ? `資料截至 ${a.as_of.replaceAll('-', '/')}。` : `Data as of ${a.as_of.replaceAll('-', '/')}. `}
        {a.cached && (a.lang === 'zh' ? '取自先前產生並複核過的回答。' : 'Served from a previously reviewed answer. ')}
        {a.reviewed === false && (a.lang === 'zh' ? '第二模型複核暫時無法使用，請自行核對來源。' : 'Second-model review was unavailable; please check the sources. ')}
        {a.disclaimer}
      </small>
    </div>
  )
}
