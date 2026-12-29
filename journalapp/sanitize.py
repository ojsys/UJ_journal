"""Rich text: one strict allowlist for everything people write in the editor.

Journal pages, abstracts, bios, cover letters and review comments are written
in the rich-text editor (or came from the old CKEditor) and are shown as HTML.
Everything is cleaned on save and again on output, by walking the parsed tree
and keeping only what the editor itself can produce:

* blocks: ``p h2 h3 h4 ul ol li blockquote hr br``
* inline: ``strong em u s sub sup a code``
* attributes: ``href`` on links (web, mail and site-relative only), ``start`` on
  numbered lists. Nothing else — no styles, classes, images or embeds.

Wrappers pasted from Word or web pages (``div``, ``span``, ``font``…) are
unwrapped so their text survives; ``script``, ``style`` and embeds are dropped
with their content. Loose text at the top level is put into paragraphs.
html5lib is already a dependency, so nothing new to install on cPanel.
"""
import html as _html
import re
from urllib.parse import urlsplit

import html5lib

_TAG = re.compile(r'</?[a-zA-Z][a-zA-Z0-9]*(\s[^<>]*)?/?>|<!--')

BLOCK = {'p', 'h2', 'h3', 'h4', 'ul', 'ol', 'li', 'blockquote'}
INLINE = {'strong', 'em', 'u', 's', 'sub', 'sup', 'a', 'code'}
VOID = {'br', 'hr'}
RENAME = {'b': 'strong', 'i': 'em', 'strike': 's', 'del': 's', 'ins': 'u',
          'h1': 'h2', 'h5': 'h4', 'h6': 'h4', 'div': 'p', 'section': 'p', 'article': 'p'}
DROP = {'script', 'style', 'iframe', 'object', 'embed', 'noscript', 'template', 'svg',
        'math', 'canvas', 'form', 'input', 'button', 'select', 'textarea', 'head', 'title',
        'meta', 'link', 'video', 'audio', 'img', 'picture', 'map', 'applet', 'frame', 'frameset'}
_TOP_INLINE = INLINE | {'br', '#text'}


def _safe_href(href):
    href = (href or '').strip()
    if not href:
        return None
    if href.startswith(('/', '#')) and not href.startswith('//'):
        return href
    try:
        scheme = urlsplit(href).scheme.lower()
    except ValueError:
        return None
    return href if scheme in ('http', 'https', 'mailto') else None


def _children(el):
    """(kind, payload) for an etree element's content: text runs and child elements."""
    if el.text:
        yield '#text', el.text
    for child in el:
        yield 'el', child
        if child.tail:
            yield '#text', child.tail


def _render(el, out, in_block):
    tag = el.tag.lower() if isinstance(el.tag, str) else ''
    if tag in DROP or not tag:
        return
    tag = RENAME.get(tag, tag)
    # A <div>/<p> inside a paragraph or list item can't nest: unwrap it.
    if tag == 'p' and in_block:
        tag = None
    if tag in VOID:
        out.append(f'<{tag}>')
        return
    attrs = ''
    if tag == 'a':
        href = _safe_href(el.get('href'))
        if not href:
            tag = None
        else:
            attrs = f' href="{_html.escape(href, quote=True)}"'
            if href.startswith(('http:', 'https:')):
                attrs += ' rel="nofollow noopener noreferrer" target="_blank"'
    elif tag == 'ol' and (el.get('start') or '').isdigit():
        attrs = f' start="{int(el.get("start"))}"'
    if tag not in BLOCK and tag not in INLINE:
        tag = None   # unknown wrapper (span, font, table…): keep the content only
    if tag:
        out.append(f'<{tag}{attrs}>')
    for kind, item in _children(el):
        if kind == '#text':
            out.append(_html.escape(item, quote=False))
        else:
            _render(item, out, in_block or tag in BLOCK)
    if tag:
        out.append(f'</{tag}>')


def _is_top_inline(el):
    tag = el.tag.lower() if isinstance(el.tag, str) else ''
    return RENAME.get(tag, tag) in _TOP_INLINE or (tag not in BLOCK and tag not in RENAME
                                                   and tag not in VOID and tag not in DROP)


_EMPTY = re.compile(r'<(p|h2|h3|h4|li|blockquote|strong|em|u|s|sub|sup)>(\s|&nbsp;|<br>)*</\1>')


def clean_html(value):
    """Safe HTML from ``value``; plain text becomes paragraphs. Empty input gives ''."""
    if not value:
        return ''
    text = str(value)
    if not _TAG.search(text):
        from django.utils.html import linebreaks
        return linebreaks(text.strip(), autoescape=True) if text.strip() else ''
    root = html5lib.parseFragment(text, treebuilder='etree', namespaceHTMLElements=False)
    out, run = [], []

    def flush():
        inner = ''.join(run).strip()
        run.clear()
        if inner and inner != '<br>':
            out.append(f'<p>{inner}</p>')

    for kind, item in _children(root):
        if kind == '#text':
            run.append(_html.escape(item, quote=False))
        elif _is_top_inline(item):
            _render(item, run, True)
        else:
            flush()
            _render(item, out, False)
    flush()
    result = ''.join(out)
    for _ in range(3):   # strip empty blocks, including ones emptied by the previous pass
        result = _EMPTY.sub('', result)
    return result.strip()


def plain_text(value, limit=None):
    """One line of text with tags removed, for meta descriptions and excerpts."""
    from django.utils.html import strip_tags
    from django.utils.text import Truncator
    spaced = _BREAK.sub(lambda m: f' {m.group(0)}', str(value or ''))    # or paragraphs run together
    text = ' '.join(_html.unescape(strip_tags(spaced)).split())
    return Truncator(text).chars(limit) if limit else text


_BREAK = re.compile(r'<\s*(br|/p|/h[1-6]|/li|/blockquote|/div|hr)\b[^>]*>', re.I)
_ITEM = re.compile(r'<\s*li\b[^>]*>', re.I)
_OL = re.compile(r'<ol\b(?:[^>]*\bstart="(\d+)")?[^>]*>(.*?)</ol>', re.I | re.S)


def plain_paragraphs(value):
    """Text with tags removed but paragraph breaks and list bullets kept: for emails."""
    from django.utils.html import strip_tags
    text = str(value or '')
    if not _TAG.search(text):
        return text.strip()
    def number(m):
        start = int(m.group(1) or 1) if (m.group(1) or '').isdigit() else 1
        items = iter(range(start, 10_000))
        return _ITEM.sub(lambda _: f'{next(items)}. ', m.group(2))
    text = _OL.sub(number, text)
    text = _ITEM.sub('• ', _BREAK.sub('\n', text))
    lines = [' '.join(line.split()) for line in _html.unescape(strip_tags(text)).splitlines()]
    out = '\n'.join(lines)
    return re.sub(r'\n{3,}', '\n\n', out).strip()


def text_length(value):
    """How many characters of actual text rich content holds (for minimum lengths)."""
    return len(plain_text(value))
