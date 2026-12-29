from django.shortcuts import redirect, get_object_or_404
from django.contrib.auth import logout
from django.contrib import messages
from django.http import HttpResponse
from django.template.loader import get_template
from django.urls import reverse
import logging

logger = logging.getLogger('journalapp')

from .models import Article, ArticleMetric


################ Authentication Views #######################


def send_welcome_email(request, user):
    # Failures are logged inside and never block registration.
    from . import emails
    emails.send_templated_email('welcome', [user.email], {
        'user_name': user.first_name or user.email,
        'dashboard_url': request.build_absolute_uri(reverse('dashboard')),
    })


def logout_view(request):
    logout(request)
    messages.success(request, "You have been successfully logged out.")
    return redirect('home')


################ End of Authentication Views #######################


_BOT_MARKERS = ('bot', 'spider', 'crawl', 'slurp', 'preview')


def _count_metric(request, article, kind):
    """Count a reader view/download of a published article, ignoring bots."""
    if article.status != 'published':
        return
    agent = request.META.get('HTTP_USER_AGENT', '').lower()
    if not agent or any(m in agent for m in _BOT_MARKERS):
        return
    ArticleMetric.bump(article, kind)


############## HERO SLIDER #############


# class AllJournalsListView(ListView):
#     model = Article
#     template_name = 'journalapp/all_journals.html'
#     context_object_name = 'journals'
#     paginate_by = 10
    
#     def get_queryset(self):
#         queryset = Article.objects.filter(status='published')
        
#         # Filter by department
#         department_id = self.request.GET.get('department')
#         if department_id:
#             queryset = queryset.filter(department_id=department_id)
        
#         # Search functionality
#         search_query = self.request.GET.get('search')
#         if search_query:
#             queryset = queryset.filter(
#                 Q(title__icontains=search_query) |
#                 Q(abstract__icontains=search_query) |
#                 Q(content__icontains=search_query)
#             )
        
#         # Sorting
#         sort_by = self.request.GET.get('sort', 'newest')
#         if sort_by == 'newest':
#             queryset = queryset.order_by('-published_at')
#         elif sort_by == 'oldest':
#             queryset = queryset.order_by('published_at')
#         elif sort_by == 'title':
#             queryset = queryset.order_by('title')
#         else:
#             queryset = queryset.order_by('-published_at')
        
#         return queryset
    
#     def get_context_data(self, **kwargs):
#         context = super().get_context_data(**kwargs)
#         context['departments'] = Department.objects.all()
#         return context


############# PDF Export ###############
def article_pdf(request, pk):
    from io import BytesIO
    from xhtml2pdf import pisa

    article = get_object_or_404(Article, pk=pk)
    if article.status != 'published':
        # Unpublished work is only for its author and the journal's editors.
        from django.http import Http404
        from .permissions import has_journal_role
        journal = article.issue.journal if article.issue_id else article.journal
        if not (request.user.is_authenticated and (
                article.author_id == request.user.pk or has_journal_role(request.user, journal))):
            raise Http404
    _count_metric(request, article, ArticleMetric.KIND_DOWNLOAD)

    # Serve the typeset PDF uploaded by the editors when there is one; only
    # fall back to rendering the article's HTML for legacy articles.
    if article.file and article.file.name.lower().endswith('.pdf'):
        from django.http import FileResponse
        filename = f"{article.title[:80].replace(' ', '_')}.pdf"
        return FileResponse(article.file.open('rb'), as_attachment=True, filename=filename,
                            content_type='application/pdf')

    template = get_template('journalapp/article_pdf.html')
    from .sanitize import clean_html
    context = {
        'article': article,
        'abstract_html': clean_html(article.abstract),
        'content_html': clean_html(article.content),
        'request': request,
    }
    html = template.render(context)

    # Create a PDF
    result = BytesIO()
    pdf = pisa.pisaDocument(BytesIO(html.encode("UTF-8")), result)

    if not pdf.err:
        response = HttpResponse(result.getvalue(), content_type='application/pdf')
        filename = f"{article.title.replace(' ', '_')}.pdf"
        response['Content-Disposition'] = f'attachment; filename="{filename}"'
        return response

    return HttpResponse("Error generating PDF", status=400)


