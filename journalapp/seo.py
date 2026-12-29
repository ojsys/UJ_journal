"""robots.txt and sitemap.xml."""
from xml.sax.saxutils import escape

from django.db.models import Q
from django.http import HttpResponse
from django.urls import reverse

from .api.public import published_articles
from .models import Issue, Journal, JournalPage, SitePage


def robots_txt(request):
    # /api/v1/public/ stays open: search engines render the React pages, which read from it.
    lines = ['User-agent: *', 'Allow: /api/v1/public/', 'Disallow: /api/', 'Disallow: /admin/', 'Disallow: /console/', 'Disallow: /auth/',
             'Disallow: /manage/', 'Disallow: /dashboard/', 'Disallow: /submissions/', 'Disallow: /guest-review/',
             '', f"Sitemap: {request.build_absolute_uri(reverse('sitemap'))}", '']
    return HttpResponse('\n'.join(lines), content_type='text/plain')


def sitemap(request):
    rows = [(reverse(n), None) for n in ('home', 'journal_list', 'all_issues', 'article_search', 'for_editors')]
    rows.append((reverse('contact'), None))
    rows += [(p.path, p.updated_at) for p in SitePage.objects.filter(is_published=True)]
    for j in Journal.objects.filter(is_active=True):
        rows += [(reverse(n, args=[j.slug]), None)
                 for n in ('journal_home', 'journal_issues', 'journal_board', 'journal_fees')]
    for p in JournalPage.objects.filter(is_published=True, journal__is_active=True).select_related('journal'):
        rows.append((reverse('journal_page', args=[p.journal.slug, p.slug]), p.updated_at))
    for i in (Issue.objects.filter(is_published=True, journal__is_active=True).exclude(volume='0')
              .select_related('journal')):
        rows.append((reverse('issue_detail', args=[i.journal.slug, i.pk]), None))
    for pk, updated in published_articles().filter(
            Q(issue__isnull=True) | Q(issue__is_published=True)).exclude(
            author__email__endswith='.invalid').order_by('-published_at').values_list('pk', 'updated_at'):
        rows.append((reverse('article_detail', args=[pk]), updated))
    body = ''.join(
        f'<url><loc>{escape(request.build_absolute_uri(u))}</loc>'
        + (f'<lastmod>{d.date().isoformat()}</lastmod>' if d else '') + '</url>\n' for u, d in rows)
    return HttpResponse('<?xml version="1.0" encoding="UTF-8"?>\n'
                        f'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n{body}</urlset>\n',
                        content_type='application/xml')
