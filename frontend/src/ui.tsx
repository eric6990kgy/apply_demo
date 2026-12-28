import { useEffect, useRef, useState } from 'react'
import type { CSSProperties, ReactNode } from 'react'

export function useMedia(query: string): boolean {
  const [on, setOn] = useState(() => matchMedia(query).matches)
  useEffect(() => {
    const m = matchMedia(query)
    const f = () => setOn(m.matches)
    f()
    m.addEventListener('change', f)
    return () => m.removeEventListener('change', f)
  }, [query])
  return on
}

export const reducedMotion = () => matchMedia('(prefers-reduced-motion: reduce)').matches

/** 數字計數器：換日期時從舊值跑到新值，中途再換會從目前位置繼續。只用在文件數，財報數字不跑動。 */
export function Count({ value }: { value: number }) {
  const [shown, setShown] = useState(value)
  const cur = useRef(value)
  useEffect(() => {
    const from = cur.current
    if (from === value) return
    let id = 0
    const start = performance.now()
    const step = (now: number) => {
      const t = reducedMotion() ? 1 : Math.min(1, (now - start) / 400)
      cur.current = t === 1 ? value : Math.round(from + (value - from) * (1 - (1 - t) ** 3))
      setShown(cur.current)
      if (t < 1) id = requestAnimationFrame(step)
    }
    id = requestAnimationFrame(step)
    return () => cancelAnimationFrame(id)
  }, [value])
  return <>{shown}</>
}

type Option<T extends string> = { value: T; label: string; aria?: string }

/** 分段切換鈕，選取底色會滑到新的選項（分頁滑動指示）。 */
export function Segmented<T extends string>({ label, options, value, onChange }: {
  label: string; options: Option<T>[]; value: T; onChange: (v: T) => void
}) {
  const i = options.findIndex(o => o.value === value)
  return (
    <div className="switch" role="group" aria-label={label} style={{ '--n': options.length, '--i': i } as CSSProperties}>
      {options.map(o => (
        <button key={o.value} type="button" aria-pressed={o.value === value} aria-label={o.aria} onClick={() => onChange(o.value)}>{o.label}</button>
      ))}
    </div>
  )
}

/** 手機用的整頁面板。用原生 dialog，焦點、Esc 與返回鍵都由瀏覽器處理。 */
export function Sheet({ title, onClose, children }: { title: string; onClose: () => void; children: ReactNode }) {
  const ref = useRef<HTMLDialogElement>(null)
  useEffect(() => {
    const d = ref.current
    if (d && !d.open) d.showModal()
  }, [])
  return (
    <dialog ref={ref} className="sheet" aria-label={title} onClose={onClose}
      onClick={e => { if (e.target === ref.current) ref.current.close() }}>
      <div className="sheet-in">
        <div className="sheet-head">
          <span>{title}</span>
          <button type="button" className="ghost" onClick={() => ref.current?.close()}>關閉</button>
        </div>
        {children}
      </div>
    </dialog>
  )
}
