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

export function useHash(): string {
  const [h, setH] = useState(location.hash)
  useEffect(() => {
    const f = () => { setH(location.hash); window.scrollTo(0, 0) }
    addEventListener('hashchange', f)
    return () => removeEventListener('hashchange', f)
  }, [])
  return h
}

export const reducedMotion = () => matchMedia('(prefers-reduced-motion: reduce)').matches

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
