"""Admin dashboard: one endpoint returning every panel on the screen.

Scoped to the journals the user may act on (optionally narrowed to one) and to
a period: ``year`` (this calendar year), ``12m`` (last 12 months) or ``all``.
"""
from datetime import timedelta
from statistics import median

from django.db.models import Count, Max, Min, Q, Sum
from django.utils import timezone
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from ..models import (
    Article, ArticleMetric, Assignment, Issue, Payment, ReviewerApplication, SiteSettings,
    Submission, SubmissionLog,
)
from ..permissions import journals_for
from .permissions import IsJournalStaff

DECISION_ACTIONS = ('Revision requested', 'Submission approved', 'Submission rejected')
ACCEPTED_STATES = ('approved', 'awaiting_payment', 'published')

STAGES = (
    ('new', 'New', ('pending', 'preparing')),
    ('review', 'Under review', ('in_review',)),
    ('reviews_in', 'Reviews in', ()),            # computed: in_review with every review back
    ('revisions', 'Revisions', ('revision_requested', 'revised')),
    ('accepted', 'Accepted', ('approved', 'awaiting_payment')),
    ('scheduled', 'Scheduled', ()),              # computed: accepted articles in a draft issue
)


def _late_revisions(subs, cutoff):
    """IDs of submissions whose latest revision request is older than ``cutoff``."""
    waiting = list(subs.filter(status='revision_requested').values_list('pk', flat=True))
    if not waiting:
        return []
    latest = dict(
        SubmissionLog.objects.filter(submission_id__in=waiting, action='Revision requested')
        .values('submission_id').annotate(at=Max('timestamp')).values_list('submission_id', 'at')
    )
    return [pk for pk in waiting if latest.get(pk) and latest[pk] < cutoff]


def _period_start(period):
    now = timezone.now()
    if period == '12m':
        return now - timedelta(days=365)
    if period == 'all':
        return None
    return now.replace(month=1, day=1, hour=0, minute=0, second=0, microsecond=0)


def _ready_for_decision(submissions):
    """Submissions in review whose current round has every reviewer finished."""
    ready = []
    for s in submissions.filter(status='in_review').prefetch_related('assignments', 'review_rounds'):
        rnd = s.current_round
        reviews = [a for a in s.assignments.all()
                   if a.role == 'reviewer' and (rnd is None or a.review_round_id == rnd.pk)]
        if reviews and all(a.status != 'active' for a in reviews):
            ready.append(s)
    return ready


def _who(user):
    if user is None:
        return 'System'
    return user.get_full_name() or user.email


class DashboardView(APIView):
    permission_classes = (IsAuthenticated, IsJournalStaff)

    def get(self, request):
        journals = journals_for(request.user)
        jid = request.query_params.get('journal')
        if jid and jid != 'all':
            journals = journals.filter(pk=jid)
        period = request.query_params.get('period', 'year')
        start = _period_start(period)
        now = timezone.now()

        subs = Submission.objects.filter(journal__in=journals)
        subs_in_period = subs.filter(submitted_at__gte=start) if start else subs

        # ---- headline numbers -------------------------------------------
        decided = subs_in_period.filter(status__in=ACCEPTED_STATES + ('rejected',))
        accepted = decided.filter(status__in=ACCEPTED_STATES).count()
        decided_n = decided.count()

        first_decisions = (
            SubmissionLog.objects
            .filter(submission__in=subs_in_period, action__in=DECISION_ACTIONS)
            .values('submission_id', 'submission__submitted_at')
            .annotate(first=Min('timestamp'))
        )
        days = [(r['first'] - r['submission__submitted_at']).total_seconds() / 86400 for r in first_decisions]

        articles = Article.objects.filter(journal__in=journals)
        published = articles.filter(status='published')
        if start:
            published = published.filter(published_at__gte=start)
        metrics = ArticleMetric.objects.filter(article__journal__in=journals)
        if start:
            metrics = metrics.filter(date__gte=start.date())
        downloads = metrics.filter(kind=ArticleMetric.KIND_DOWNLOAD).aggregate(n=Sum('count'))['n'] or 0

        stats = {
            'submissions': subs_in_period.count(),
            'in_review': subs.filter(status__in=('in_review', 'with_editor')).count(),
            'median_days_to_decision': round(median(days)) if days else None,
            'acceptance_rate': round(100 * accepted / decided_n) if decided_n else None,
            'published': published.count(),
            'downloads': downloads,
        }

        # ---- needs your attention ---------------------------------------
        tasks = []
        new = subs.filter(status='pending').order_by('submitted_at')
        if new.exists():
            oldest = (now - new.first().submitted_at).days
            tasks.append({
                'kind': 'desk_check', 'count': new.count(),
                'title': f"{new.count()} new submission{'s' if new.count() != 1 else ''} need a desk check",
                'body': f"Oldest waiting {oldest} day{'s' if oldest != 1 else ''}",
                'cta': 'Review', 'href': '/console/submissions?tab=new',
            })
        ready = _ready_for_decision(subs)
        if ready:
            tasks.append({
                'kind': 'decide', 'count': len(ready),
                'title': f"{len(ready)} manuscript{'s' if len(ready) != 1 else ''} ready for a decision",
                'body': 'All reviews are in', 'cta': 'Decide',
                'href': f'/console/submissions/{ready[0].pk}' if len(ready) == 1 else '/console/submissions?tab=review',
            })
        rules = SiteSettings.load()
        thin = [
            sub for sub in subs.filter(status='in_review').annotate(
                n_rev=Count('assignments', filter=Q(assignments__role='reviewer')
                            & ~Q(assignments__status='declined')))
            if sub.n_rev < rules.reviewers_per_manuscript
        ]
        if thin:
            tasks.append({
                'kind': 'needs_reviewers', 'count': len(thin),
                'title': f"{len(thin)} manuscript{'s' if len(thin) != 1 else ''} need{'s' if len(thin) == 1 else ''} more reviewers",
                'body': f'Fewer than {rules.reviewers_per_manuscript} reviewers assigned',
                'cta': 'Assign',
                'href': f'/console/submissions/{thin[0].pk}' if len(thin) == 1 else '/console/submissions?tab=review',
            })
        overdue = Assignment.objects.filter(
            submission__journal__in=journals, role='reviewer', status='active',
            assigned_at__lt=now - timedelta(days=rules.review_days),
        ).count()
        if overdue:
            tasks.append({
                'kind': 'overdue', 'count': overdue,
                'title': f"{overdue} review{'s' if overdue != 1 else ''} overdue",
                'body': f'Active for more than {rules.review_days} days. Send reminders or replace reviewers',
                'cta': 'Chase', 'href': '/console/submissions?tab=review',
            })
        late = _late_revisions(subs, now - timedelta(days=rules.revision_days))
        if late:
            tasks.append({
                'kind': 'late_revisions', 'count': len(late),
                'title': f"{len(late)} revision{'s' if len(late) != 1 else ''} past due",
                'body': f'Requested more than {rules.revision_days} days ago', 'cta': 'Follow up',
                'href': f'/console/submissions/{late[0]}' if len(late) == 1 else '/console/submissions?tab=revisions',
            })
        apps = ReviewerApplication.objects.filter(status='pending')
        if jid and jid != 'all':
            apps = apps.filter(journals_of_interest__in=journals)
        apps_n = apps.distinct().count()
        if apps_n:
            tasks.append({
                'kind': 'applications', 'count': apps_n,
                'title': f"{apps_n} reviewer application{'s' if apps_n != 1 else ''} to approve",
                'body': 'From the "Become a reviewer" form', 'cta': 'Approve',
                'href': '/console/reviewers?tab=apps',
            })
        draft_issues = Issue.objects.filter(journal__in=journals, is_published=False).select_related('journal')
        for issue in draft_issues:
            missing = issue.articles.exclude(status='published').filter(Q(file='') | Q(file__isnull=True)).count()
            if missing:
                tasks.append({
                    'kind': 'missing_pdf', 'count': missing,
                    'title': f"{issue.journal.short_name} Vol. {issue.volume}"
                             f"{f', No. {issue.number}' if issue.number else ''} is missing "
                             f"{missing} PDF{'s' if missing != 1 else ''}",
                    'body': 'Upload before publishing the issue', 'cta': 'Fix',
                    'href': f'/console/issues?journal={issue.journal_id}&issue={issue.pk}',
                })

        # ---- pipeline ---------------------------------------------------
        counts = dict(subs.values_list('status').annotate(n=Count('pk')))
        reviews_in = len(ready)
        scheduled = articles.filter(issue__is_published=False).exclude(status='published').count()
        stages = []
        for key, label, states in STAGES:
            n = sum(counts.get(s, 0) for s in states)
            if key == 'review':
                n -= reviews_in
            if key == 'reviews_in':
                n = reviews_in + counts.get('with_editor', 0)
            if key == 'scheduled':
                n = scheduled
            stages.append({'key': key, 'label': label, 'count': max(n, 0)})

        # ---- most read --------------------------------------------------
        per_article = (
            metrics.values('article_id')
            .annotate(views=Sum('count', filter=Q(kind=ArticleMetric.KIND_VIEW)),
                      downloads=Sum('count', filter=Q(kind=ArticleMetric.KIND_DOWNLOAD)))
        )
        ranked = sorted(per_article, key=lambda r: (r['views'] or 0) + (r['downloads'] or 0), reverse=True)[:5]
        by_id = Article.objects.select_related('journal', 'issue').in_bulk([r['article_id'] for r in ranked])
        top = []
        for r in ranked:
            a = by_id.get(r['article_id'])
            if not a:
                continue
            top.append({
                'id': a.pk, 'title': a.title,
                'journal': a.journal.short_name if a.journal else '',
                'color': a.journal.color if a.journal else '#3D4753',
                'issue': f"Vol. {a.issue.volume}{f', No. {a.issue.number}' if a.issue.number else ''}" if a.issue else '',
                'views': r['views'] or 0, 'downloads': r['downloads'] or 0,
            })

        # ---- next issues ------------------------------------------------
        next_issues = []
        for issue in draft_issues.prefetch_related('articles').order_by('target_date', 'year', 'volume', 'number')[:4]:
            arts = list(issue.articles.all())
            ready_n = sum(1 for a in arts if a.file and a.status != 'draft')
            planned = issue.planned_articles or len(arts) or 0
            next_issues.append({
                'id': issue.pk, 'journal_id': issue.journal_id,
                'journal': issue.journal.short_name, 'color': issue.journal.color,
                'label': f"Vol. {issue.volume}{f', No. {issue.number}' if issue.number else ''}",
                'target_date': issue.target_date, 'ready': ready_n, 'planned': planned,
                'pct': round(100 * ready_n / planned) if planned else 0,
            })

        # ---- recent activity --------------------------------------------
        logs = (SubmissionLog.objects.filter(submission__journal__in=journals)
                .select_related('user', 'submission').order_by('-timestamp')[:8])
        activity = [{
            'text': f"{_who(l.user)}: {l.action} — {l.submission.anonymized_identifier}",
            'when': l.timestamp, 'href': f'/console/submissions/{l.submission_id}',
        } for l in logs]

        # ---- payments ---------------------------------------------------
        month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        pays = Payment.objects.filter(submission__journal__in=journals)
        payments = {
            'received_this_month': pays.filter(status='success', paid_at__gte=month_start).count(),
            'pending': pays.filter(status='pending').count(),
        }

        return Response({
            'greeting_name': request.user.first_name or request.user.get_full_name() or request.user.email,
            'stats': stats, 'tasks': tasks, 'stages': stages, 'top': top,
            'next_issues': next_issues, 'activity': activity, 'payments': payments,
        })
