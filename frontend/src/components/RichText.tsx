import { useEffect, useId, useReducer, useRef, useState, type ReactNode } from 'react'
import type { Editor } from '@tiptap/core'
import type { Toolbar } from '../editor/core'
import './richtext.css'

type Engine = NonNullable<Window['JosEditor']>

let enginePromise: Promise<Engine> | null = null

/** Load the editor engine once: from source in dev, from static/app/editor.js in production. */
function loadEngine(): Promise<Engine> {
  if (enginePromise) return enginePromise
  enginePromise = import.meta.env.DEV
    ? import('../editor/core').then(() => window.JosEditor!)
    : new Promise<Engine>((resolve, reject) => {
      if (window.JosEditor) return resolve(window.JosEditor)
      const src = document.querySelector<HTMLMetaElement>('meta[name="jos-editor"]')?.content
      if (!src) return reject(new Error('Editor script not configured'))
      const s = document.createElement('script')
      s.src = src
      s.async = true
      s.onload = () => (window.JosEditor ? resolve(window.JosEditor) : reject(new Error('Editor failed to start')))
      s.onerror = () => reject(new Error('Editor failed to load'))
      document.head.appendChild(s)
    })
  enginePromise.catch(() => { enginePromise = null })   // allow a retry on the next mount
  return enginePromise
}

export interface RichTextProps {
  label: ReactNode
  value: string
  onChange: (html: string) => void
  /** basic: inline formatting, lists, links. full: adds headings, quotes and rules. */
  toolbar?: Toolbar
  hint?: ReactNode
  error?: string
  placeholder?: string
  required?: boolean
  disabled?: boolean
  minHeight?: number
  /** Show a word count, and warn above this many words. */
  maxWords?: number
  /** Show a character count, and say how many are still needed. */
  minChars?: number
}

const countWords = (t: string) => (t.trim() ? t.trim().split(/\s+/).length : 0)

export default function RichText(p: RichTextProps) {
  const id = useId()
  const host = useRef<HTMLDivElement>(null)
  const editorRef = useRef<Editor | null>(null)
  const engineRef = useRef<Engine | null>(null)
  const lastEmitted = useRef(p.value)
  const onChange = useRef(p.onChange)
  onChange.current = p.onChange
  const [, rerender] = useReducer((n: number) => n + 1, 0)
  const [status, setStatus] = useState<'loading' | 'ready' | 'failed'>('loading')
  const [linkOpen, setLinkOpen] = useState(false)
  const describedBy = [p.hint ? `${id}-hint` : '', p.error ? `${id}-err` : '', `${id}-count`].filter(Boolean).join(' ')

  // Create the editor once the engine is loaded.
  useEffect(() => {
    let alive = true
    loadEngine().then((engine) => {
      if (!alive || !host.current) return
      engineRef.current = engine
      editorRef.current = engine.createEditor({
        element: host.current,
        content: p.value,
        toolbar: p.toolbar ?? 'basic',
        placeholder: p.placeholder,
        editable: !p.disabled,
        attributes: {
          role: 'textbox', 'aria-multiline': 'true', 'aria-labelledby': `${id}-label`,
          'aria-describedby': describedBy, ...(p.required ? { 'aria-required': 'true' } : {}),
        },
        onUpdate: (html) => { lastEmitted.current = html; onChange.current(html) },
        onState: rerender,
      })
      setStatus('ready')
    }, () => alive && setStatus('failed'))
    return () => { alive = false; editorRef.current?.destroy(); editorRef.current = null }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  // Outside changes to the value (a reset, or a different record) replace the content.
  useEffect(() => {
    const ed = editorRef.current
    if (ed && p.value !== lastEmitted.current) {
      lastEmitted.current = p.value
      ed.commands.setContent(p.value || '', { emitUpdate: false })
    }
  }, [p.value])

  useEffect(() => { editorRef.current?.setEditable(!p.disabled) }, [p.disabled])
  useEffect(() => {
    editorRef.current?.setOptions({
      editorProps: { attributes: { class: 'rte__body', role: 'textbox', 'aria-multiline': 'true',
        'aria-labelledby': `${id}-label`, 'aria-describedby': describedBy,
        'aria-invalid': p.error ? 'true' : 'false', ...(p.required ? { 'aria-required': 'true' } : {}) } },
    })
  }, [p.error, describedBy, id, p.required])

  const ed = editorRef.current
  const text = ed ? ed.getText() : ''
  const words = countWords(text)
  const chars = text.trim().length
  const overWords = p.maxWords !== undefined && words > p.maxWords

  if (status === 'failed') {
    // The editor script couldn't load (offline, blocked): a plain box still lets people work.
    return (
      <div className="field">
        <label htmlFor={`${id}-fb`}>{p.label}</label>
        <textarea id={`${id}-fb`} className="textarea input" rows={6} value={htmlToText(p.value)} disabled={p.disabled}
          aria-invalid={!!p.error} onChange={(e) => { lastEmitted.current = e.target.value; p.onChange(e.target.value) }} />
        <span className="field__hint">The formatting toolbar couldn’t load, so this is plain text. Line breaks are kept.</span>
        {p.error && <span className="field__error">{p.error}</span>}
      </div>
    )
  }

  const run = (fn: (e: Editor) => void) => () => { if (ed) fn(ed) }
  const btn = (label: string, title: string, active: boolean, action: () => void, extra?: { disabled?: boolean; style?: React.CSSProperties; shortcut?: string }) => (
    <button key={title} type="button" className="rte__btn" title={extra?.shortcut ? `${title} (${extra.shortcut})` : title}
      aria-label={title} aria-pressed={active} disabled={!ed || p.disabled || extra?.disabled}
      onMouseDown={(e) => e.preventDefault()} onClick={action} style={extra?.style}>{label}</button>
  )
  const full = (p.toolbar ?? 'basic') === 'full'
  const mod = typeof navigator !== 'undefined' && /Mac|iP(hone|ad)/.test(navigator.platform) ? '⌘' : 'Ctrl+'

  return (
    <div className="field">
      <span id={`${id}-label`} onClick={() => ed?.commands.focus()}>{p.label}{p.required && <span aria-hidden="true"> *</span>}</span>
      <div className={`rte${p.error ? ' rte--error' : ''}${p.disabled ? ' rte--disabled' : ''}`}
        onKeyDown={(e) => { if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') { e.preventDefault(); if (ed) setLinkOpen(true) } }}>
        <div className="rte__bar" role="toolbar" aria-label="Formatting">
          {full && <>
            {btn('Text', 'Normal text', !!ed?.isActive('paragraph'), run((e) => e.chain().focus().setParagraph().run()))}
            {btn('H2', 'Heading', !!ed?.isActive('heading', { level: 2 }), run((e) => e.chain().focus().toggleHeading({ level: 2 }).run()))}
            {btn('H3', 'Subheading', !!ed?.isActive('heading', { level: 3 }), run((e) => e.chain().focus().toggleHeading({ level: 3 }).run()))}
            <span className="rte__sep" aria-hidden="true" />
          </>}
          {btn('B', 'Bold', !!ed?.isActive('bold'), run((e) => e.chain().focus().toggleBold().run()), { style: { fontWeight: 700 }, shortcut: `${mod}B` })}
          {btn('I', 'Italic', !!ed?.isActive('italic'), run((e) => e.chain().focus().toggleItalic().run()), { style: { fontStyle: 'italic' }, shortcut: `${mod}I` })}
          {btn('U', 'Underline', !!ed?.isActive('underline'), run((e) => e.chain().focus().toggleUnderline().run()), { style: { textDecoration: 'underline' }, shortcut: `${mod}U` })}
          {btn('x²', 'Superscript', !!ed?.isActive('superscript'), run((e) => e.chain().focus().toggleSuperscript().run()))}
          {btn('x₂', 'Subscript', !!ed?.isActive('subscript'), run((e) => e.chain().focus().toggleSubscript().run()))}
          <span className="rte__sep" aria-hidden="true" />
          {btn('• List', 'Bulleted list', !!ed?.isActive('bulletList'), run((e) => e.chain().focus().toggleBulletList().run()))}
          {btn('1. List', 'Numbered list', !!ed?.isActive('orderedList'), run((e) => e.chain().focus().toggleOrderedList().run()))}
          {full && btn('“ ”', 'Quote', !!ed?.isActive('blockquote'), run((e) => e.chain().focus().toggleBlockquote().run()))}
          {full && btn('—', 'Divider line', false, run((e) => e.chain().focus().setHorizontalRule().run()))}
          <span className="rte__sep" aria-hidden="true" />
          {btn('Link', 'Link', !!ed?.isActive('link'), () => setLinkOpen((o) => !o), { shortcut: `${mod}K` })}
          <span className="rte__sep" aria-hidden="true" />
          {btn('↶', 'Undo', false, run((e) => e.chain().focus().undo().run()), { disabled: !ed?.can().undo(), shortcut: `${mod}Z` })}
          {btn('↷', 'Redo', false, run((e) => e.chain().focus().redo().run()), { disabled: !ed?.can().redo(), shortcut: `${mod}⇧Z` })}
        </div>
        {linkOpen && ed && engineRef.current && <LinkForm editor={ed} safeHref={engineRef.current.safeHref} onClose={() => { setLinkOpen(false); ed.commands.focus() }} />}
        {status === 'loading' && <div className="rte__loading" style={{ minHeight: p.minHeight ?? 140 }} aria-busy="true">Loading editor…</div>}
        <div ref={host} className="rte__host" style={{ ['--rte-min' as string]: `${p.minHeight ?? 140}px`, display: status === 'ready' ? undefined : 'none' }} />
      </div>
      <div className="rte__foot">
        {p.hint ? <span id={`${id}-hint`} className="field__hint">{p.hint}</span> : <span />}
        <span id={`${id}-count`} className={`field__hint rte__count${overWords ? ' rte__count--over' : ''}`} aria-live="polite">
          {p.maxWords !== undefined ? `${words} / ${p.maxWords} words`
            : p.minChars !== undefined ? (chars < p.minChars ? `${p.minChars - chars} more characters needed` : `${words} words`)
              : words > 0 ? `${words} words` : ''}
        </span>
      </div>
      {p.error && <span id={`${id}-err`} className="field__error">{p.error}</span>}
    </div>
  )
}

function LinkForm({ editor, safeHref, onClose }: { editor: Editor; safeHref: (s: string) => string | null; onClose: () => void }) {
  const current = (editor.getAttributes('link').href as string | undefined) ?? ''
  const [url, setUrl] = useState(current)
  const [err, setErr] = useState('')
  const input = useRef<HTMLInputElement>(null)
  useEffect(() => { input.current?.focus(); input.current?.select() }, [])
  const apply = () => {
    const href = safeHref(url)
    if (!href) { setErr('Use a web address (https://…), an email address, or a page on this site (/…).'); return }
    const chain = editor.chain().focus().extendMarkRange('link')
    if (editor.state.selection.empty && !editor.isActive('link')) {
      chain.insertContent({ type: 'text', text: url.trim(), marks: [{ type: 'link', attrs: { href } }] }).run()
    } else {
      chain.setLink({ href }).run()
    }
    onClose()
  }
  return (
    <div className="rte__link" role="group" aria-label="Link"
      onKeyDown={(e) => { if (e.key === 'Escape') { e.preventDefault(); onClose() } if (e.key === 'Enter') { e.preventDefault(); apply() } }}>
      <input ref={input} className="input" type="text" inputMode="url" value={url} placeholder="https://… or /journals/…"
        aria-label="Link address" aria-invalid={!!err} onChange={(e) => { setUrl(e.target.value); setErr('') }} />
      <button type="button" className="btn btn--sm btn--primary" onClick={apply}>{current ? 'Update' : 'Add link'}</button>
      {current && <button type="button" className="btn btn--sm" onClick={() => { editor.chain().focus().extendMarkRange('link').unsetLink().run(); onClose() }}>Remove link</button>}
      <button type="button" className="btn btn--sm" onClick={onClose}>Cancel</button>
      {err && <span className="field__error" style={{ flexBasis: '100%' }}>{err}</span>}
    </div>
  )
}

/** Rich text from the server (already sanitised there), shown with consistent typography. */
export function RichView({ html, className = '', empty }: { html: string | null | undefined; className?: string; empty?: ReactNode }) {
  if (!html) return empty ? <>{empty}</> : null
  return <div className={`rich ${className}`} dangerouslySetInnerHTML={{ __html: html }} />
}

/** Plain text from editor HTML, for the fallback box. */
function htmlToText(html: string): string {
  if (!html || !/<[a-z]/i.test(html)) return html
  const doc = new DOMParser().parseFromString(html.replace(/<\/(p|h[1-6]|li|blockquote)>/gi, '$&\n').replace(/<br\s*\/?>/gi, '\n'), 'text/html')
  return (doc.body.textContent ?? '').replace(/\n{3,}/g, '\n\n').trim()
}

/** Characters of actual text in editor HTML (tags and extra spaces ignored), for minimum lengths. */
export function richTextLength(html: string): number {
  if (!html) return 0
  const doc = new DOMParser().parseFromString(html.replace(/<\/(p|h[1-6]|li|blockquote)>/gi, '$& '), 'text/html')
  return (doc.body.textContent ?? '').replace(/\s+/g, ' ').trim().length
}
