"""Django side of the public React site.

Each public URL returns the React shell (``spa/index.html`` with the ``site``
bundle), but Django still fills in what crawlers read before any JavaScript
runs: the page title, description, canonical link, Open Graph tags, Google
Scholar ``citation_*`` tags for articles, and a plain HTML copy of the main
content inside ``#root`` (React replaces it on load). A missing journal, issue
or article returns a real 404.
"""
from django.conf import settings
from django.shortcuts import get_object_or_404, render
from django.template.loader import render_to_string
from django.urls import reverse
from django.views.decorators.csrf import ensure_csrf_cookie

from . import citations
from .api.public import (
    in_page_order,
    article_journal, author_data, author_names, get_journal, issue_label, published_articles,
)
from .models import Issue, Journal, JournalPage, SitePage, SiteSettings
from .sanitize import clean_html, plain_text


def _shell(request, *, title=None, description='', og_type='website', image=None,
           citation=None, json_ld='', fallback='', status=200, noindex=False):
    s = SiteSettings.load()
    site_title = s.site_title or 'Jos eJournals'
    return render(request, 'spa/index.html', {
        'entry': 'site',
        'vite_dev_server': settings.VITE_DEV_SERVER.rstrip('/'),
        'meta': {
            'title': f'{title} · {site_title}' if title else site_title,
            'description': plain_text(description or s.site_description, 300),
            'canonical': request.build_absolute_uri(request.path),
            'og_type': og_type, 'image': request.build_absolute_uri(image) if image else None,
            'site_name': site_title, 'noindex': noindex,
        },
        'citation': citation, 'json_ld': json_ld,
        'fallback': fallback,
    }, status=status)


def _fallback(template, **ctx):
    return render_to_string(f'spa/fallback/{template}.html', ctx)


def _img(f):
    try:
        return f.url if f else None
    except ValueError:
        return None


# ----------------------------------------------------------------------- pages

@ensure_csrf_cookie
def home(request):
    journals = Journal.objects.filter(is_active=True).order_by('order', 'name')
    latest = published_articles().select_related('journal', 'issue__journal').order_by('-published_at')[:6]
    return _shell(request, fallback=_fallback('home', journals=journals, articles=latest))


@ensure_csrf_cookie
def journal_list(request):
    journals = Journal.objects.filter(is_active=True).order_by('order', 'name')
    return _shell(request, title='Journals', fallback=_fallback('home', journals=journals, articles=[]))


@ensure_csrf_cookie
def journal_home(request, slug):
    j = get_journal(slug)
    return _shell(request, title=j.name, description=j.tagline or j.description, image=_img(j.cover_image) or _img(j.logo),
                  fallback=_fallback('journal', journal=j, about=clean_html(j.about or j.description)))


@ensure_csrf_cookie
def journal_board(request, slug):
    j = get_journal(slug)
    return _shell(request, title=f'Editorial board · {j.short_name}', description=f'Editorial board of {j.name}.',
                  fallback=_fallback('board', journal=j, members=j.board_members.filter(is_active=True)))


@ensure_csrf_cookie
def journal_issues(request, slug):
    j = get_journal(slug)
    issues = j.issues.filter(is_published=True).order_by('-year', '-volume', '-number')
    return _shell(request, title=f'Issues · {j.short_name}', description=f'All published issues of {j.name}.',
                  fallback=_fallback('issues', journal=j, issues=issues))


@ensure_csrf_cookie
def issue_detail(request, slug, pk):
    j = get_journal(slug)
    i = get_object_or_404(Issue, pk=pk, journal=j, is_published=True)
    arts = in_page_order(i.articles.filter(status='published'))
    label = issue_label(i)
    return _shell(request, title=f'{label} · {j.short_name}', description=i.description or f'{j.name}, {label}.',
                  image=_img(i.cover_image),
                  fallback=_fallback('issue', journal=j, issue=i, label=label, articles=arts))


@ensure_csrf_cookie
def journal_page(request, slug, page_slug):
    j = get_journal(slug)
    p = get_object_or_404(JournalPage, journal=j, slug=page_slug, is_published=True)
    body = clean_html(p.content)
    return _shell(request, title=f'{p.title} · {j.short_name}', description=body,
                  fallback=_fallback('page', journal=j, title=p.title, body=body))


@ensure_csrf_cookie
def article_detail(request, pk):
    a = get_object_or_404(published_articles().select_related('journal', 'issue__journal', 'author')
                          .prefetch_related('authors'), pk=pk)
    j = article_journal(a)
    pdf = request.build_absolute_uri(reverse('article_pdf', args=[a.pk])) if a.file else None
    citation = {
        'title': a.title,
        'authors': [{'name': x.name, 'affiliation': x.affiliation} for x in a.authors.all()]
        or [{'name': n, 'affiliation': ''} for n in author_names(a)],
        'date': a.published_at.strftime('%Y/%m/%d') if a.published_at else None,
        'journal': j.name if j else None,
        'issns': [x for x in (j.issn_online, j.issn_print) if x] if j else [],
        'volume': a.issue.volume if a.issue_id else None,
        'issue': a.issue.number if a.issue_id else None,
        'firstpage': a.page_start, 'lastpage': a.page_end, 'doi': a.doi,
        'keywords': a.keywords, 'pdf_url': pdf,
        'abstract_url': request.build_absolute_uri(request.path),
    }
    ld = citations.json_ld(a, citation['authors'], j, citation['abstract_url'], pdf, plain_text(a.abstract, 5000))
    if a.is_sample:
        citation_tags, ld = None, ''
    else:
        citation_tags = citation
    return _shell(request, title=a.title, description=a.abstract, og_type='article', citation=citation_tags, json_ld=ld,
                  noindex=a.is_sample,
                  fallback=_fallback('article', article=a, journal=j, authors=citation['authors'],
                                     abstract=clean_html(a.abstract), pdf=pdf,
                                     references=citations.reference_list(a.extracted_citations)))


def current_issue(request, slug):
    """A link that always opens the newest issue."""
    from django.shortcuts import redirect
    j = get_journal(slug)
    latest = j.issues.filter(is_published=True).first()
    return redirect('issue_detail', slug=j.slug, pk=latest.pk) if latest else redirect('journal_issues', slug=j.slug)


@ensure_csrf_cookie
def journal_fees(request, slug):
    j = get_journal(slug)
    return _shell(request, title=f'Fees · {j.short_name}', description=f'What {j.name} charges authors, and when.')


@ensure_csrf_cookie
def author_page(request, slug):
    data = author_data(slug)
    if data is None:
        from django.http import Http404
        raise Http404
    return _shell(request, title=data['name'], description=f"Articles by {data['name']}.",
                  fallback=_fallback('author', author=data))


@ensure_csrf_cookie
def site_page(request, slug):
    p = get_object_or_404(SitePage, slug=slug, is_published=True)
    body = clean_html(p.content)
    return _shell(request, title=p.title, description=body, fallback=_fallback('page', journal=None, title=p.title, body=body))


@ensure_csrf_cookie
def contact(request):
    return _shell(request, title='Contact us', description='How to reach the editorial offices.')


@ensure_csrf_cookie
def for_editors(request):
    return _shell(request, title='Help for editors', description='How manuscripts move from submission to publication.')


@ensure_csrf_cookie
def verify_certificate(request):
    return _shell(request, title='Verify a reviewer certificate', noindex=bool(request.GET),
                  description='Check that a peer-review certificate issued by one of our journals is genuine.')


@ensure_csrf_cookie
def search(request):
    return _shell(request, title='Search articles', noindex=bool(request.GET))


@ensure_csrf_cookie
def archives(request):
    issues = (Issue.objects.filter(is_published=True, journal__is_active=True).select_related('journal')
              .order_by('-year', '-volume', '-number'))
    return _shell(request, title='Archives', description='Every published issue across the journals.',
                  fallback=_fallback('issues', journal=None, issues=issues))


def not_found(request, exception=None):
    """404 for any public URL, drawn by the React site."""
    return _shell(request, title='Page not found', status=404, noindex=True)



# ------------------------------------------------- account, author, reviewer

def _private(request, title):
    """A personal page: never indexed, no crawler copy."""
    return _shell(request, title=title, noindex=True)


def _signin(request):
    from django.contrib.auth.views import redirect_to_login
    return redirect_to_login(request.get_full_path())


def _account_page(title, *, login_required=True):
    @ensure_csrf_cookie
    def view(request, *args, **kwargs):
        if login_required and not request.user.is_authenticated:
            return _signin(request)
        return _private(request, title)
    return view


@ensure_csrf_cookie
def signed_out_page(request, *args, **kwargs):
    """Sign in, register, password reset. Signed-in people go to their dashboard."""
    from django.shortcuts import redirect
    from .api.account import landing_for, safe_next
    if request.user.is_authenticated and not request.path.startswith('/password-reset'):
        return redirect(safe_next(request, request.GET.get('next'), request.user))
    titles = {'/login/': 'Sign in', '/register/': 'Create an account'}
    return _private(request, titles.get(request.path, 'Reset your password'))


@ensure_csrf_cookie
def dashboard(request, *args, **kwargs):
    from django.shortcuts import redirect
    from .middleware import is_staff_member
    if not request.user.is_authenticated:
        return _signin(request)
    if is_staff_member(request.user) and not request.GET.get('as'):
        return redirect('/console/')
    return _private(request, 'My dashboard')


@ensure_csrf_cookie
def author_submission(request, pk, *args, **kwargs):
    """An author's manuscript page; editors are sent to the console instead."""
    from django.shortcuts import redirect
    from .models import Submission
    from .permissions import WORKFLOW_ROLES, has_journal_role
    if not request.user.is_authenticated:
        return _signin(request)
    sub = get_object_or_404(Submission, pk=pk)
    if sub.author_id != request.user.pk:
        if has_journal_role(request.user, sub.journal, roles=WORKFLOW_ROLES):
            return redirect(f'/console/submissions/{pk}')
        from django.http import Http404
        raise Http404
    return _private(request, sub.title)


profile = _account_page('My profile')
submission_list = _account_page('My submissions')
submission_new = _account_page('Submit a manuscript')
my_reviews = _account_page('My reviews')
review_page = _account_page('Review')
guest_page = _account_page('Review', login_required=False)
reviewer_apply = _account_page('Volunteer as a reviewer', login_required=False)
