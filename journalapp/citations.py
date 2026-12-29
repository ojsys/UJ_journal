"""Reference formats, reference lists and author identities for articles.

Bylines are plain text (``ArticleAuthor.name``), so everything here works from
the name as typed: "Ada N. Eze", "Eze, Ada N." and "Prof. Ada Eze" all give the
surname Eze.
"""
import json
import re

from django.utils.text import slugify

HONORIFICS = {'prof', 'professor', 'dr', 'mr', 'mrs', 'ms', 'miss', 'engr', 'barr', 'rev', 'sir', 'phd', 'associate', 'assoc'}
MONTHS = ('Jan.', 'Feb.', 'Mar.', 'Apr.', 'May', 'Jun.', 'Jul.', 'Aug.', 'Sep.', 'Oct.', 'Nov.', 'Dec.')


def _strip_titles(name):
    words = name.replace('(', ' ').replace(')', ' ').split()
    kept = [w for w in words if w.strip('.,').lower() not in HONORIFICS]
    return ' '.join(kept or words)


def split_name(name):
    """``(given names, surname)`` from a byline name."""
    name = _strip_titles(name).strip(' ,')
    if ',' in name:
        last, _, given = name.partition(',')
        return given.strip(), last.strip()
    given, _, last = name.rpartition(' ')
    return given.strip(), last.strip()


def _initials(given):
    parts = [p for p in re.split(r'[\s.]+', given) if p]
    return ' '.join('-'.join(f'{h[0].upper()}.' for h in p.split('-') if h) for p in parts)


def author_slug(name):
    """The key of an author's page. Bylines that match ignoring titles share one."""
    given, last = split_name(name)
    return slugify(f'{given} {last}')


def _year(a):
    if a.issue_id:
        return a.issue.year
    return a.published_at.year if a.published_at else 'n.d.'


def _pages(a, dash='–'):
    return f'{a.page_start}{dash}{a.page_end}' if a.page_start and a.page_end else a.page_start


def apa(a, names, journal):
    people = []
    for n in names:
        given, last = split_name(n)
        people.append(f'{last}, {_initials(given)}' if given else last)
    if len(people) > 20:
        who = ', '.join(people[:19]) + ', … ' + people[-1]
    elif len(people) > 1:
        who = ', '.join(people[:-1]) + ', & ' + people[-1]
    else:
        who = people[0] if people else 'Anonymous'
    title = a.title.rstrip('.')
    out = f"{who}{'' if who.endswith('.') else '.'} ({_year(a)}). {title}{'' if title.endswith(('?', '!')) else '.'}"
    if journal:
        out += f' {journal.name}'
        if a.issue_id:
            out += f', {a.issue.volume}' + (f'({a.issue.number})' if a.issue.number else '')
        if a.page_start:
            out += f', {_pages(a)}'
        out += '.'
    return out + (f' https://doi.org/{a.doi}' if a.doi else '')


def ieee(a, names, journal):
    people = []
    for n in names:
        given, last = split_name(n)
        people.append(f'{_initials(given)} {last}'.strip())
    if len(people) > 6:
        who = f'{people[0]} et al.'
    elif len(people) > 2:
        who = ', '.join(people[:-1]) + ', and ' + people[-1]
    else:
        who = ' and '.join(people) or 'Anonymous'
    bits = [f'{who}, “{a.title.rstrip(".")},”']
    tail = []
    if journal:
        tail.append(journal.name)
    if a.issue_id:
        tail.append(f'vol. {a.issue.volume}')
        if a.issue.number:
            tail.append(f'no. {a.issue.number}')
    if a.page_start:
        tail.append(('pp. ' if a.page_end else 'p. ') + _pages(a))
    tail.append(str(_year(a)))
    if a.doi:
        tail.append(f'doi: {a.doi}')
    return f"{bits[0]} {', '.join(tail)}."


def ris(a, names, journal):
    """RIS, which Zotero, Mendeley and EndNote import."""
    rows = [('TY', 'JOUR'), ('TI', a.title)]
    for n in names:
        given, last = split_name(n)
        rows.append(('AU', f'{last}, {given}' if given else last))
    rows += [('T2', journal.name if journal else ''), ('PY', _year(a) if _year(a) != 'n.d.' else ''),
             ('VL', a.issue.volume if a.issue_id else ''), ('IS', a.issue.number if a.issue_id else ''),
             ('SP', a.page_start), ('EP', a.page_end),
             ('SN', (journal.issn_online or journal.issn_print) if journal else ''), ('DO', a.doi)]
    rows += [('KW', k.strip()) for k in (a.keywords or '').split(',') if k.strip()]
    return '\n'.join(f'{k}  - {" ".join(str(v).split())}' for k, v in rows if v) + '\nER  - '


def reference_list(text):
    """The article's references, one per line, without any typed numbering."""
    out = []
    for line in (text or '').splitlines():
        line = re.sub(r'^\s*(?:\[\d{1,3}\]|\d{1,3}[.)])\s+', '', line).strip()
        if line:
            out.append(line)
    return out


def json_ld(a, authors, journal, url, pdf_url, abstract):
    """schema.org ScholarlyArticle, escaped so it can sit inside a <script> tag."""
    data = {
        '@context': 'https://schema.org', '@type': 'ScholarlyArticle',
        'headline': a.title, 'name': a.title, 'url': url, 'abstract': abstract,
        'author': [{'@type': 'Person', 'name': x['name'],
                    **({'affiliation': {'@type': 'Organization', 'name': x['affiliation']}} if x['affiliation'] else {})}
                   for x in authors],
        'datePublished': a.published_at.date().isoformat() if a.published_at else None,
        'keywords': a.keywords, 'pageStart': a.page_start, 'pageEnd': a.page_end,
        'sameAs': f'https://doi.org/{a.doi}' if a.doi else None,
        'encoding': {'@type': 'MediaObject', 'contentUrl': pdf_url, 'encodingFormat': 'application/pdf'} if pdf_url else None,
    }
    if journal:
        part = {'@type': 'Periodical', 'name': journal.name}
        issn = [x for x in (journal.issn_online, journal.issn_print) if x]
        if issn:
            part['issn'] = issn
        if a.issue_id:
            part = {'@type': 'PublicationVolume', 'volumeNumber': a.issue.volume, 'isPartOf': part}
            if a.issue.number:
                part = {'@type': 'PublicationIssue', 'issueNumber': a.issue.number, 'isPartOf': part}
        data['isPartOf'] = part
        if journal.published_by:
            data['publisher'] = {'@type': 'Organization', 'name': journal.published_by}
    text = json.dumps({k: v for k, v in data.items() if v}, ensure_ascii=False)
    return text.replace('<', '\\u003c').replace('>', '\\u003e').replace('&', '\\u0026')
