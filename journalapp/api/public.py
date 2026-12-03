"""Read-only API behind the public React site. No login needed.

Only published content leaves here: active journals, published issues and
published articles. Rich text is sanitised (see ``sanitize.clean_html``), and
nothing about the editorial process (reviewers, logs, drafts) is exposed.
"""
from django.core.paginator import Paginator
from django.db.models import Count, Q
from django.http import Http404
from django.shortcuts import get_object_or_404
from django.urls import reverse
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from ..models import (
    Article, ArticleMetric, EditorialBoardMember, HeroSlide, Issue, Journal, JournalPage, SiteSettings,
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


def article_card(a):
    j = article_journal(a)
    return {
        'id': a.pk, 'title': a.title, 'authors': author_names(a),
        'abstract': plain_text(a.abstract, 280),
        'journal': journal_tag(j),
        'issue': {'id': a.issue_id, 'label': issue_label(a.issue)} if a.issue_id else None,
        'pages': a.page_numbers, 'published_at': a.published_at,
        'has_pdf': bool(a.file),
    }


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
            'journals': [{**journal_tag(j), 'tagline': j.tagline} for j in Journal.objects.filter(is_active=True).order_by('order', 'name')],
            'user': user,
        })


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
        })


class JournalList(PublicView):
    def get(self, request):
        return Response([journal_card(j) for j in _journal_queryset()])


# --------------------------------------------------------------------- journal

class JournalHome(PublicView):
    def get(self, request, slug):
        j = get_journal(slug)
        issues = (j.issues.filter(is_published=True)
                  .annotate(article_count=Count('articles', filter=Q(articles__status='published'))))
        latest = issues.first()
        recent = (published_articles().filter(Q(journal=j) | Q(issue__journal=j))
                  .select_related('journal', 'issue__journal', 'author').prefetch_related('authors')
                  .order_by('-published_at')[:5])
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
        arts = (i.articles.filter(status='published').select_related('journal', 'issue__journal', 'author')
                .prefetch_related('authors').order_by('page_start', 'title'))
        return Response({
            'journal': {**journal_tag(j), 'pages': nav_pages(j)},
            'issue': {**issue_card(i, len(arts)), 'description_html': clean_html(i.description)},
            'articles': [article_card(a) for a in arts],
        })


class JournalPageView(PublicView):
    def get(self, request, slug, page_slug):
        j = get_journal(slug)
        p = get_object_or_404(JournalPage, journal=j, slug=page_slug, is_published=True)
        return Response({'journal': {**journal_tag(j), 'pages': nav_pages(j)},
                         'title': p.title, 'content': clean_html(p.content), 'updated_at': p.updated_at})


# -------------------------------------------------------------------- articles

def citation(a):
    """APA-style reference for the article page's “Cite” box."""
    names = author_names(a)
    year = a.published_at.year if a.published_at else (a.issue.year if a.issue_id else 'n.d.')
    j = article_journal(a)
    parts = [f"{', '.join(names) or 'Anon.'} ({year}). {a.title}."]
    if j:
        src = j.name
        if a.issue_id:
            src += f", {a.issue.volume}" + (f"({a.issue.number})" if a.issue.number else '')
        if a.page_numbers:
            src += f", {a.page_numbers}"
        parts.append(src + '.')
    if a.doi:
        parts.append(f"https://doi.org/{a.doi}")
    return ' '.join(parts)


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
        from django.db.models import Sum
        totals = {k: a.metrics.filter(kind=k).aggregate(n=Sum('count'))['n'] or 0
                  for k in (ArticleMetric.KIND_VIEW, ArticleMetric.KIND_DOWNLOAD)}
        return Response({
            **article_card(a),
            'abstract_html': clean_html(a.abstract),
            'keywords': [k.strip() for k in (a.keywords or '').split(',') if k.strip()],
            'authors_full': [{'name': x.name, 'affiliation': x.affiliation, 'is_corresponding': x.is_corresponding}
                             for x in a.authors.all()] or [{'name': n, 'affiliation': '', 'is_corresponding': True}
                                                           for n in author_names(a)],
            'doi': a.doi,
            'journal_full': {**journal_tag(j), 'issn_print': j.issn_print, 'issn_online': j.issn_online,
                             'pages': nav_pages(j)} if j else None,
            'pdf_url': reverse('article_pdf', args=[a.pk]) if a.file else None,
            'citation': citation(a), 'bibtex': bibtex(a),
            'views': totals[ArticleMetric.KIND_VIEW], 'downloads': totals[ArticleMetric.KIND_DOWNLOAD],
            'related': [article_card(r) for r in related],
        })


class Search(PublicView):
    SORTS = {'newest': ('-published_at',), 'oldest': ('published_at',), 'title': ('title',)}

    def get(self, request):
        qp = request.query_params
        qs = published_articles()
        q = qp.get('q', '').strip()
        if q:
            match = (Q(title__icontains=q) | Q(abstract__icontains=q) | Q(keywords__icontains=q)
                     | Q(authors__name__icontains=q) | Q(doi__icontains=q))
            qs = qs.filter(pk__in=Article.objects.filter(match).values('pk'))
        if qp.get('journal'):
            qs = qs.filter(Q(journal__slug=qp['journal']) | Q(issue__journal__slug=qp['journal']))
        if qp.get('year', '').isdigit():
            qs = qs.filter(published_at__year=int(qp['year']))
        qs = (qs.select_related('journal', 'issue__journal', 'author').prefetch_related('authors')
              .order_by(*self.SORTS.get(qp.get('sort'), self.SORTS['newest']), '-pk'))
        page = Paginator(qs, 10).get_page(qp.get('page'))
        years = sorted({d.year for d in published_articles().dates('published_at', 'year')}, reverse=True)
        return Response({'results': [article_card(a) for a in page.object_list], 'total': page.paginator.count,
                         'page': page.number, 'pages': page.paginator.num_pages, 'years': years})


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
