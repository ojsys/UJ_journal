"""Read-only API behind the public React site. No login needed.

Only published content leaves here: active journals, published issues and
published articles. Rich text is sanitised (see ``sanitize.clean_html``), and
nothing about the editorial process (reviewers, logs, drafts) is exposed.
"""
from collections import Counter

from django.core.paginator import Paginator
from django.db.models import Count, Q, Sum
from django.db.models.functions import Coalesce
from django.http import Http404
from django.shortcuts import get_object_or_404
from django.urls import reverse
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from .. import citations, google_auth
from ..models import (
    Article, ArticleAuthor, ArticleMetric, EditorialBoardMember, HeroSlide, IndexingService, Issue, Journal,
    JournalPage, ReviewCertificate, SitePage, SiteSettings,
)
from ..sanitize import clean_html, plain_text


class PublicView(APIView):
    # Read-only; session auth stays on so SiteInfo can show who is signed in.
    permission_classes = (AllowAny,)


def published_articles():
    return Article.objects.filter(status='published').filter(
        Q(journal__is_active=True) | Q(journal__isnull=True, issue__journal__is_active=True))


def _url(f):
    try:
        return f.url if f else None
    except ValueError:
        return None


def article_journal(a):
    return a.issue.journal if a.issue_id else a.journal


def issue_label(i):
    return f"Vol. {i.volume}" + (f", No. {i.number}" if i.number else '') + f" ({i.year})"


def journal_tag(j):
    if not j:
        return None
    return {'slug': j.slug, 'name': j.name, 'short_name': j.short_name, 'color': j.color}


def author_names(a):
    names = [x.name for x in a.authors.all()]
    if names:
        return names
    return [a.author.get_full_name() or 'Unknown author'] if a.author_id else []


def bylines(a):
    """Names with the slug of their author page; blank when they have no page."""
    listed = [{'name': x.name, 'slug': citations.author_slug(x.name)} for x in a.authors.all()]
    return listed or [{'name': n, 'slug': ''} for n in author_names(a)]


def in_page_order(articles):
    """Contents-page order. Page numbers are stored as text, where 108 sorts before 20."""
    return sorted(articles, key=lambda a: (int(a.page_start) if a.page_start.isdecimal() else 10 ** 6, a.title))


def article_card(a):
    j = article_journal(a)
    return {
        'id': a.pk, 'title': a.title, 'authors': author_names(a), 'bylines': bylines(a),
        'abstract': plain_text(a.abstract, 280),
        'journal': journal_tag(j),
        'issue': {'id': a.issue_id, 'label': issue_label(a.issue), 'is_published': a.issue.is_published} if a.issue_id else None,
        'pages': a.page_numbers, 'published_at': a.published_at, 'doi': a.doi,
        'has_pdf': bool(a.file),
    }


CARD_RELATED = ('journal', 'issue__journal', 'author')


def in_journal(j):
    return Q(journal=j) | Q(issue__journal=j)


def with_views(qs):
    return qs.annotate(view_total=Coalesce(
        Sum('metrics__count', filter=Q(metrics__kind=ArticleMetric.KIND_VIEW)), 0))


def most_read(articles, n=5):
    qs = (with_views(articles).filter(view_total__gt=0).select_related(*CARD_RELATED)
          .prefetch_related('authors').order_by('-view_total', '-pk')[:n])
    return [{**article_card(a), 'views': a.view_total} for a in qs]


def _bylines(articles):
    return ArticleAuthor.objects.filter(article__in=articles.values('pk'))


def stats(articles):
    """Headline numbers for a set of published articles."""
    totals = dict(ArticleMetric.objects.filter(article__in=articles.values('pk'))
                  .values_list('kind').annotate(n=Sum('count')))
    return {
        'articles': articles.count(),
        'authors': len({citations.author_slug(n) for n in _bylines(articles).values_list('name', flat=True)} - {''}),
        'views': totals.get(ArticleMetric.KIND_VIEW, 0), 'downloads': totals.get(ArticleMetric.KIND_DOWNLOAD, 0),
    }


def top_authors(articles, n=5):
    """Authors with more than one article here. Emails stay private."""
    count, latest = Counter(), {}
    seen = set()
    for pk, name, aff in _bylines(articles).order_by('-article__published_at', 'pk').values_list(
            'article_id', 'name', 'affiliation'):
        slug = citations.author_slug(name)
        if not slug or (pk, slug) in seen:
            continue
        seen.add((pk, slug))
        count[slug] += 1
        known = latest.setdefault(slug, {'slug': slug, 'name': name, 'affiliation': aff})
        known['affiliation'] = known['affiliation'] or aff
    return [{**latest[s], 'articles': c} for s, c in count.most_common(n) if c > 1]


def indexing(j=None):
    """Indexes and memberships: site-wide ones, plus a journal's own."""
    qs = IndexingService.objects.filter(is_active=True)
    qs = qs.filter(Q(journal=None) | Q(journal=j)) if j else qs.filter(journal=None)
    return [{'name': s.name, 'url': s.url, 'logo': _url(s.logo)} for s in qs]


def issue_card(i, article_count=None):
    return {
        'id': i.pk, 'label': issue_label(i), 'volume': i.volume, 'number': i.number, 'year': i.year,
        'title': i.title, 'description': plain_text(i.description, 240),
        'cover': _url(i.cover_image), 'pdf': _url(i.document),
        'published_date': i.published_date, 'journal': journal_tag(i.journal),
        'article_count': article_count if article_count is not None else getattr(i, 'article_count', None),
    }


def _journal_queryset():
    return (Journal.objects.filter(is_active=True)
            .annotate(article_count=Count('articles', filter=Q(articles__status='published'), distinct=True),
                      issue_count=Count('issues', filter=Q(issues__is_published=True), distinct=True))
            .order_by('order', 'name'))


def journal_card(j):
    return {
        **journal_tag(j), 'abbreviation': j.abbreviation, 'tagline': j.tagline,
        'description': plain_text(j.description, 260), 'logo': _url(j.logo), 'cover': _url(j.cover_image),
        'issn_print': j.issn_print, 'issn_online': j.issn_online,
        'article_count': getattr(j, 'article_count', None), 'issue_count': getattr(j, 'issue_count', None),
    }


def get_journal(slug):
    return get_object_or_404(Journal, slug=slug, is_active=True)


def nav_pages(j):
    return [{'slug': p.slug, 'title': p.title}
            for p in j.pages.filter(is_published=True, show_in_nav=True).order_by('order', 'title')]


# ------------------------------------------------------------------ site shell

class SiteInfo(PublicView):
    """What every public page needs: settings, the journals menu, who's signed in."""
    def get(self, request):
        from ..middleware import is_staff_member
        s = SiteSettings.load()
        u = request.user
        user = None
        if u.is_authenticated:
            user = {
                'name': u.get_full_name() or u.email, 'email': u.email,
                'is_staff': is_staff_member(u),
                'is_reviewer': u.assigned_submissions.exists(),
            }
        return Response({
            'site_title': s.site_title or 'Jos eJournals',
            'site_description': s.site_description,
            'logo': _url(s.logo),
            'footer_text': s.footer_text, 'contact_email': s.contact_email, 'contact_phone': s.contact_phone,
            'postal_address': s.postal_address,
            'social': {k: getattr(s, f'{k}_url') for k in ('facebook', 'twitter', 'instagram', 'linkedin')
                       if getattr(s, f'{k}_url')},
            'call_for_papers': s.call_for_papers_text if s.show_call_for_papers else '',
            'accept_reviewer_applications': s.accept_reviewer_applications,
            'google_sign_in': google_auth.is_configured() and s.google_sign_in, 'analytics_id': s.analytics_id,
            'pages': [{'title': p.title, 'path': p.path}
                      for p in SitePage.objects.filter(is_published=True, show_in_footer=True)],
            'journals': [{**journal_tag(j), 'tagline': j.tagline} for j in Journal.objects.filter(is_active=True).order_by('order', 'name')],
            'user': user,
        })


class SitePageView(PublicView):
    """About us, Privacy, and other pages about the whole site."""
    def get(self, request, slug):
        p = get_object_or_404(SitePage, slug=slug, is_published=True)
        return Response({'slug': p.slug, 'title': p.title, 'content': clean_html(p.content), 'updated_at': p.updated_at})


class Contact(PublicView):
    """Each journal's own editorial address."""
    def get(self, request):
        return Response([{**journal_tag(j), 'contact_email': j.contact_email, 'published_by': j.published_by}
                         for j in Journal.objects.filter(is_active=True).order_by('order', 'name')])


class Home(PublicView):
    def get(self, request):
        latest = published_articles().select_related('journal', 'issue__journal', 'author').prefetch_related('authors')
        featured = (Issue.objects.filter(featured=True, is_published=True, journal__is_active=True)
                    .select_related('journal')
                    .annotate(article_count=Count('articles', filter=Q(articles__status='published'))))
        return Response({
            'slides': [{'title': h.title, 'subtitle': h.subtitle, 'image': _url(h.image),
                        'button_text': h.button_text, 'button_url': h.button_url}
                       for h in HeroSlide.objects.filter(is_active=True).order_by('order')],
            'journals': [journal_card(j) for j in _journal_queryset()],
            'latest_articles': [article_card(a) for a in latest.order_by('-published_at')[:6]],
            'featured_issues': [issue_card(i) for i in featured[:3]],
            'stats': stats(published_articles()), 'most_read': most_read(published_articles()),
            'indexing': indexing(),
        })


class JournalList(PublicView):
    def get(self, request):
        return Response([journal_card(j) for j in _journal_queryset()])


# --------------------------------------------------------------------- journal

class JournalHome(PublicView):
    def get(self, request, slug):
        j = get_journal(slug)
        issues = (j.issues.filter(is_published=True)
                  .annotate(article_count=Count('articles', filter=Q(articles__status='published')))
                  .order_by('-year', '-volume', '-number'))   # annotating drops the model's own ordering
        latest = issues.first()
        recent = (published_articles().filter(Q(journal=j) | Q(issue__journal=j))
                  .select_related('journal', 'issue__journal', 'author').prefetch_related('authors')
                  .order_by('-published_at')[:5])
        everything = published_articles().filter(in_journal(j))
        editors = j.board_members.filter(is_active=True, section=EditorialBoardMember.SECTION_BOARD)[:4]
        return Response({
            **journal_card(j),
            'about': clean_html(j.about), 'description_html': clean_html(j.description),
            'published_by': j.published_by, 'contact_email': j.contact_email,
            'pages': nav_pages(j),
            'issue_count': issues.count(),
            'latest_issue': issue_card(latest) if latest else None,
            'recent_issues': [issue_card(i) for i in issues[:4]],
            'recent_articles': [article_card(a) for a in recent],
            'lead_editors': [board_member(m) for m in editors],
            'stats': stats(everything), 'most_read': most_read(everything), 'top_authors': top_authors(everything),
            'indexing': indexing(j),
            'guidelines': [{'title': r.title, 'content': clean_html(r.content)} for r in j.rubrics.all()],
            'checklist': [{'text': c.text, 'help_text': c.help_text}
                          for c in j.checklist_items.filter(is_active=True)],
        })


def board_member(m):
    return {
        'name': m.display_name, 'initials': m.initials, 'position': m.position, 'title': m.title,
        'affiliation': m.affiliation, 'country': m.country, 'orcid': m.orcid,
        'photo': _url(m.photo), 'bio': clean_html(m.bio),
    }


class JournalBoard(PublicView):
    def get(self, request, slug):
        j = get_journal(slug)
        members = list(j.board_members.filter(is_active=True))
        sections = []
        for code, label in EditorialBoardMember.SECTION_CHOICES:
            people = [board_member(m) for m in members if m.section == code]
            if people:
                sections.append({'label': label, 'members': people})
        return Response({'journal': {**journal_tag(j), 'pages': nav_pages(j)}, 'sections': sections})


class JournalIssues(PublicView):
    def get(self, request, slug):
        j = get_journal(slug)
        issues = (j.issues.filter(is_published=True)
                  .annotate(article_count=Count('articles', filter=Q(articles__status='published')))
                  .order_by('-year', '-volume', '-number'))
        years = []
        for i in issues:
            if not years or years[-1]['year'] != i.year:
                years.append({'year': i.year, 'issues': []})
            years[-1]['issues'].append(issue_card(i))
        return Response({'journal': {**journal_tag(j), 'pages': nav_pages(j)}, 'years': years})


class IssueDetail(PublicView):
    def get(self, request, slug, pk):
        j = get_journal(slug)
        i = get_object_or_404(Issue, pk=pk, journal=j, is_published=True)
        arts = in_page_order(i.articles.filter(status='published').select_related('journal', 'issue__journal', 'author')
                             .prefetch_related('authors'))
        return Response({
            'journal': {**journal_tag(j), 'pages': nav_pages(j)},
            'issue': {**issue_card(i, len(arts)), 'description_html': clean_html(i.description)},
            'articles': [article_card(a) for a in arts],
            **self.neighbours(j, i),
        })

    @staticmethod
    def neighbours(j, issue):
        ordered = list(j.issues.filter(is_published=True))   # newest first
        at = next(n for n, x in enumerate(ordered) if x.pk == issue.pk)
        link = lambda x: {'id': x.pk, 'label': issue_label(x)}
        return {'newer': link(ordered[at - 1]) if at else None,
                'older': link(ordered[at + 1]) if at + 1 < len(ordered) else None}


class JournalFees(PublicView):
    """What authors pay, and when."""
    def get(self, request, slug):
        j = get_journal(slug)
        fee = getattr(j, 'fee', None)
        charged = bool(fee and fee.is_active and fee.amount)
        return Response({'journal': {**journal_tag(j), 'pages': nav_pages(j)},
                         'fee': f'{fee.currency} {fee.amount:,.2f}' if charged else None,
                         'submission_fee': (f'{fee.currency} {fee.submission_charge:,.2f}'
                                            if fee and fee.submission_charge else None),
                         'note': fee.note if fee else '',
                         'contact_email': j.contact_email or SiteSettings.load().contact_email})


class AuthorPage(PublicView):
    """Everything published here under one byline. Same-named people share a page."""
    def get(self, request, slug):
        data = author_data(slug)
        if data is None:
            raise Http404
        return Response(data)


def author_data(slug):
    mine = [x for x in _bylines(published_articles()).order_by('-article__published_at', 'pk')
            .values('article_id', 'name', 'affiliation') if citations.author_slug(x['name']) == slug]
    if not mine or not slug:
        return None
    arts = (published_articles().filter(pk__in={x['article_id'] for x in mine}).select_related(*CARD_RELATED)
            .prefetch_related('authors').order_by('-published_at', '-pk'))
    return {'name': mine[0]['name'], 'affiliation': next((x['affiliation'] for x in mine if x['affiliation']), ''),
            'articles': [article_card(a) for a in arts]}


class CertificateCheck(PublicView):
    """Is this reviewer certificate genuine? Says nothing about the manuscript."""
    def get(self, request):
        c = ReviewCertificate.find(request.query_params.get('code'))
        if c is None:
            return Response({'valid': False})
        return Response({'valid': True, 'code': c.code, 'reviewer': c.reviewer_name,
                         'journal': c.assignment.submission.journal.name,
                         'reviewed_on': c.assignment.completed_at or c.issued_at})


class JournalPageView(PublicView):
    def get(self, request, slug, page_slug):
        j = get_journal(slug)
        p = get_object_or_404(JournalPage, journal=j, slug=page_slug, is_published=True)
        return Response({'journal': {**journal_tag(j), 'pages': nav_pages(j)},
                         'title': p.title, 'content': clean_html(p.content), 'updated_at': p.updated_at})


# -------------------------------------------------------------------- articles

def bibtex(a):
    j = article_journal(a)
    key = (author_names(a) or ['anon'])[0].split()[-1].lower() + str(a.published_at.year if a.published_at else '')
    fields = {'title': a.title, 'author': ' and '.join(author_names(a)), 'journal': j.name if j else '',
              'year': a.published_at.year if a.published_at else (a.issue.year if a.issue_id else ''),
              'volume': a.issue.volume if a.issue_id else '', 'number': a.issue.number if a.issue_id else '',
              'pages': (a.page_numbers or '').replace('-', '--'), 'doi': a.doi}
    body = ',\n'.join(f'  {k} = {{{v}}}' for k, v in fields.items() if v)
    return f'@article{{{key},\n{body}\n}}'


def is_bot(request):
    from ..views import _BOT_MARKERS
    agent = request.META.get('HTTP_USER_AGENT', '').lower()
    return not agent or any(m in agent for m in _BOT_MARKERS)


class ArticleDetail(PublicView):
    def get(self, request, pk):
        a = get_object_or_404(published_articles().select_related('journal', 'issue__journal', 'author')
                              .prefetch_related('authors'), pk=pk)
        if not is_bot(request) and request.query_params.get('count') != '0':
            ArticleMetric.bump(a, ArticleMetric.KIND_VIEW)
        j = article_journal(a)
        related = (published_articles().filter(Q(journal=j) | Q(issue__journal=j)).exclude(pk=a.pk)
                   .select_related('journal', 'issue__journal', 'author').prefetch_related('authors')
                   .order_by('-published_at')[:4]) if j else []
        totals = {k: a.metrics.filter(kind=k).aggregate(n=Sum('count'))['n'] or 0
                  for k in (ArticleMetric.KIND_VIEW, ArticleMetric.KIND_DOWNLOAD)}
        return Response({
            **article_card(a),
            'abstract_html': clean_html(a.abstract),
            'keywords': [k.strip() for k in (a.keywords or '').split(',') if k.strip()],
            'authors_full': [{'name': x.name, 'affiliation': x.affiliation, 'is_corresponding': x.is_corresponding,
                              'slug': citations.author_slug(x.name)}
                             for x in a.authors.all()] or [{'name': n, 'affiliation': '', 'is_corresponding': True,
                                                            'slug': ''} for n in author_names(a)],
            'references': citations.reference_list(a.extracted_citations),
            'journal_full': {**journal_tag(j), 'issn_print': j.issn_print, 'issn_online': j.issn_online,
                             'pages': nav_pages(j)} if j else None,
            'pdf_url': reverse('article_pdf', args=[a.pk]) if a.file else None,
            'citation': citations.apa(a, author_names(a), j), 'ieee': citations.ieee(a, author_names(a), j),
            'bibtex': bibtex(a), 'ris': citations.ris(a, author_names(a), j),
            'views': totals[ArticleMetric.KIND_VIEW], 'downloads': totals[ArticleMetric.KIND_DOWNLOAD],
            'related': [article_card(r) for r in related],
        })


class Search(PublicView):
    SORTS = {'newest': ('-published_at',), 'oldest': ('published_at',), 'title': ('title',), 'views': ('-view_total',)}
    FIELDS = {'title': 'title', 'abstract': 'abstract', 'keywords': 'keywords', 'authors': 'authors__name', 'doi': 'doi'}

    def get(self, request):
        qp = request.query_params
        qs = published_articles()
        q = qp.get('q', '').strip()
        if q:
            chosen = [f for f in qp.get('in', '').split(',') if f in self.FIELDS] or self.FIELDS
            match = Q()
            for f in chosen:
                match |= Q(**{f'{self.FIELDS[f]}__icontains': q})
            qs = qs.filter(pk__in=Article.objects.filter(match).values('pk'))
        if qp.get('journal'):
            qs = qs.filter(Q(journal__slug=qp['journal']) | Q(issue__journal__slug=qp['journal']))
        if qp.get('year', '').isdigit():
            qs = qs.filter(published_at__year=int(qp['year']))
        volumes = sorted({v for v in qs.values_list('issue__volume', flat=True) if v},
                         key=lambda v: (int(v) if v.isdigit() else 0, v), reverse=True) if qp.get('journal') else []
        if qp.get('journal') and qp.get('volume'):
            qs = qs.filter(issue__volume=qp['volume'])
        if qp.get('keyword'):
            qs = qs.filter(keywords__icontains=qp['keyword'])
        keywords = Counter()
        spelling = {}
        for text in qs.values_list('keywords', flat=True):
            for k in {k.strip() for k in (text or '').split(',') if k.strip()}:
                keywords[k.lower()] += 1
                spelling.setdefault(k.lower(), k)
        qs = (with_views(qs).select_related('journal', 'issue__journal', 'author').prefetch_related('authors')
              .order_by(*self.SORTS.get(qp.get('sort'), self.SORTS['newest']), '-pk'))
        page = Paginator(qs, 10).get_page(qp.get('page'))
        years = sorted({d.year for d in published_articles().dates('published_at', 'year')}, reverse=True)
        return Response({'results': [article_card(a) for a in page.object_list], 'total': page.paginator.count,
                         'page': page.number, 'pages': page.paginator.num_pages, 'years': years, 'volumes': volumes,
                         'keywords': [{'name': spelling[k], 'count': n} for k, n in keywords.most_common(12)]})


class Archives(PublicView):
    def get(self, request):
        qs = (Issue.objects.filter(is_published=True, journal__is_active=True).select_related('journal')
              .annotate(article_count=Count('articles', filter=Q(articles__status='published')))
              .order_by('-year', '-volume', '-number'))
        if request.query_params.get('journal'):
            qs = qs.filter(journal__slug=request.query_params['journal'])
        return Response([issue_card(i) for i in qs])


def not_found():
    raise Http404
