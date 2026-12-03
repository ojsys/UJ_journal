/**
 * The rich-text editor engine (TipTap / ProseMirror), built on its own as
 * static/app/editor.js and loaded only on pages that have an editor, so public
 * readers never download it. It exposes `window.JosEditor.createEditor`.
 *
 * The schema matches the server's allowlist (journalapp/sanitize.py): anything
 * else pasted in (Word styles, images, tables) is dropped on the way in.
 */
import { Editor } from '@tiptap/core'
import StarterKit from '@tiptap/starter-kit'
import { CharacterCount, Placeholder } from '@tiptap/extensions'
import Subscript from '@tiptap/extension-subscript'
import Superscript from '@tiptap/extension-superscript'

export type Toolbar = 'basic' | 'full'

export interface CreateOptions {
  element: HTMLElement
  content: string
  toolbar: Toolbar
  placeholder?: string
  editable?: boolean
  attributes?: Record<string, string>
  onUpdate: (html: string) => void
  onState: () => void
}

/** Accept web, mail and site-relative links only; mirrors the server. */
export function safeHref(raw: string): string | null {
  const href = raw.trim()
  if (!href) return null
  if (href.startsWith('/') && !href.startsWith('//')) return href
  if (href.startsWith('#')) return href
  if (/^mailto:/i.test(href)) return href
  if (/^https?:\/\//i.test(href)) return href
  if (/^[\w.-]+\.[a-z]{2,}(\/|$)/i.test(href)) return `https://${href}`   // "example.org/x"
  if (/^[^\s@]+@[^\s@]+\.[a-z]{2,}$/i.test(href)) return `mailto:${href}`
  return null
}

export function isEmpty(editor: Editor): boolean {
  return editor.isEmpty || editor.getText().trim() === ''
}

export function createEditor(o: CreateOptions): Editor {
  const full = o.toolbar === 'full'
  return new Editor({
    element: o.element,
    content: o.content || '',
    editable: o.editable ?? true,
    extensions: [
      StarterKit.configure({
        heading: full ? { levels: [2, 3] } : false,
        blockquote: full ? {} : false,
        horizontalRule: full ? {} : false,
        code: false,
        codeBlock: false,
        link: {
          openOnClick: false,
          autolink: true,
          linkOnPaste: true,
          defaultProtocol: 'https',
          isAllowedUri: (url) => safeHref(url) !== null,
          HTMLAttributes: { rel: 'nofollow noopener noreferrer', target: '_blank' },
        },
      }),
      Subscript,
      Superscript,
      Placeholder.configure({ placeholder: o.placeholder ?? '' }),
      CharacterCount,
    ],
    editorProps: { attributes: { class: 'rte__body', ...(o.attributes ?? {}) } },
    onUpdate: ({ editor }) => o.onUpdate(isEmpty(editor) ? '' : editor.getHTML()),
    onTransaction: () => o.onState(),
    onFocus: () => o.onState(),
    onBlur: () => o.onState(),
  })
}

declare global {
  interface Window { JosEditor?: { createEditor: typeof createEditor; safeHref: typeof safeHref; isEmpty: typeof isEmpty } }
}
window.JosEditor = { createEditor, safeHref, isEmpty }
