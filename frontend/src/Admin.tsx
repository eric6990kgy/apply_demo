import { useEffect, useState } from 'react'
import { api } from './api'
import type { AdminStats, EvalReport } from './api'
import type { Theme } from './theme'
import { Segmented } from './ui'

const TYPE: Record<string, string> = {
  metric: '已回答', narrative: '已回答', not_published: '說明尚未公布', not_found: '找不到', refused: '拒答', out_of_scope: '超出範圍', error: '服務忙線',
}
const pct = (v: number) => `${(v * 100).toFixed(1).replace('.0', '')}%`
const when = (ts: string) => `${Number(ts.slice(5, 7))}/${Number(ts.slice(8, 10))} ${ts.slice(11, 16)}`

export function Admin({ theme, setTheme }: { theme: Theme; setTheme: (t: Theme) => void }) {

  const [days, setDays] = useState<'7' | '30'>('7')
  const [dev, setDev] = useState(false)
  const [stats, setStats] = useState<AdminStats | null>(null)
  const [report, setReport] = useState<EvalReport | null>(null)
  const [failed, setFailed] = useState(false)

  useEffect(() => {
    let live = true
    api.stats(Number(days), dev).then(s => { if (live) { setStats(s); setFailed(false) } }).catch(() => live && setFailed(true))
    return () => { live = false }
  }, [days, dev])
  useEffect(() => { api.evalLatest().then(setReport).catch(() => setReport(null)) }, [])

  const missed = report?.kpis.filter(k => !k.ok) ?? []
  const max = Math.max(1, ...(stats?.topics.map(t => t.count) ?? []))
  return (
    <div className="admin">
      <header className="top">
        <h1>IR 後台</h1>
        <div className="actions">
          <a className="ghost" href="#">回到問答</a>
          <Segmented label="顯示模式" value={theme} onChange={setTheme}
            options={[{ value: 'dark', label: '深', aria: '深色模式' }, { value: 'light', label: '淺', aria: '淺色模式' }]} />
        </div>
      </header>

      <section aria-labelledby="ad-ask">
        <div className="ad-head">
          <h2 id="ad-ask">投資人在問什麼</h2>
          <div className="ad-tools">
            {stats && stats.dev_count > 0 && (
              <label><input type="checkbox" checked={dev} onChange={e => setDev(e.target.checked)} />包含 {stats.dev_count} 筆開發測試</label>
            )}
            <Segmented label="期間" value={days} onChange={setDays} options={[{ value: '7', label: '近 7 天' }, { value: '30', label: '近 30 天' }]} />
          </div>
        </div>
        {failed && <p className="ad-empty">沒有連上伺服器，請確認後端已啟動。</p>}
        {stats && !failed && (stats.total === 0
          ? <p className="ad-empty">這段期間還沒有人提問。回到問答頁問一題，這裡就會出現。</p>
          : <>
            <p className="ad-sum">共 <b>{stats.total}</b> 題，回答了 <b>{stats.answered}</b> 題，找不到答案 <b>{stats.unanswered}</b> 題，
              拒答 <b>{stats.refused}</b> 題，超出範圍 <b>{stats.out_of_scope}</b> 題。</p>
            <div className="ad-cols">
              <div>
                <h3>熱門議題</h3>
                {stats.topics.length === 0 && <p className="ad-empty">還沒有。</p>}
                <ol className="ad-topics">
                  {stats.topics.map(t => (
                    <li key={t.topic}>
                      <div><b>{t.topic}</b><span>{t.count} 題</span></div>
                      <i style={{ width: `${t.count / max * 100}%` }} aria-hidden="true" />
                      <small>{t.examples.join('　')}</small>
                    </li>
                  ))}
                </ol>
              </div>
              <div>
                <h3>答不出來的問題</h3>
                {stats.missing.length === 0 && <p className="ad-empty">沒有。</p>}
                <ul className="ad-list">
                  {stats.missing.map(m => (
                    <li key={m.question}><b>{m.question}</b><small>{m.reason}　{m.count > 1 && `問了 ${m.count} 次　`}查詢日 {m.as_of.replaceAll('-', '/')}</small></li>
                  ))}
                </ul>
                <h3>最近的提問</h3>
                <ul className="ad-list">
                  {stats.recent.map(r => <li key={r.ts + r.question}><b>{r.question}</b><small>{when(r.ts)}　{TYPE[r.type] ?? r.type}</small></li>)}
                </ul>
              </div>
            </div>
          </>)}
      </section>

      <section aria-labelledby="ad-kpi">
        <div className="ad-head"><h2 id="ad-kpi">回答可不可信</h2></div>
        {!report && <p className="ad-empty">還沒有評測報告。</p>}
        {report && <>
          <p className="ad-sum">{missed.length === 0 ? '五個指標都達標。' : `五個指標中，${missed.map(k => k.label).join('、')}還沒達標。`}
            財務數字題 {report.numeric[0]}/{report.numeric[1]} 答對。</p>
          {report.holdout && <p className="ad-note">這份題庫曾用來找錯與修正，成績會偏高。另外 {report.holdout.questions} 題沒用過的新題，中英各問一次，
            答對 {report.holdout.accuracy[0]}/{report.holdout.accuracy[1]}。</p>}
          <div className="ad-scroll">
            <table>
              <thead><tr><th scope="col">指標</th><th scope="col">結果</th><th scope="col">門檻</th><th scope="col">怎麼算</th></tr></thead>
              <tbody>
                {report.kpis.map(k => (
                  <tr key={k.key} className={k.ok ? '' : 'miss'}>
                    <th scope="row">{k.label}</th>
                    <td><b>{pct(k.value)}</b> {k.passed}/{k.total}{!k.ok && <em>未達標</em>}</td>
                    <td>{pct(k.target)}</td><td>{k.how}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <h3>評測沒通過的題目</h3>
          {report.failures.length === 0 && <p className="ad-empty">沒有。</p>}
          <ul className="ad-list">
            {report.failures.map(f => <li key={f.id + f.lang}><b>{f.question}</b><small>{f.id}　錯在：{f.reason}</small></li>)}
          </ul>
          <p className="ad-foot">評測時間 {report.generated.replace('T', ' ')}，回答模型 {report.answer_model}，評分模型 {report.judge_model}。
            題目與標準答案由開發者整理，尚未由其他人複查。</p>
        </>}
      </section>
    </div>
  )
}
