"""Submissions: the editorial workflow from desk check to production.

Flow: new → review copy prepared → reviewers assigned (in review) → reviews in
→ decision (revise / accept / reject). Revised manuscripts can go out for
another round. Accepted ones are sent to production: a draft article is
created in a chosen issue, and publishing that issue publishes it.
"""
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404
from django.urls import reverse
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .. import emails
from ..sanitize import clean_html, plain_paragraphs
from ..models import (
    Article, ArticleAuthor, Assignment, DocumentVersion, GuestReviewer, Issue, Payment,
    SiteSettings, Submission, SubmissionLog,
)
from ..permissions import DECISION_ROLES, PRODUCTION_ROLES, WORKFLOW_ROLES, has_journal_role, journals_for
from .permissions import IsJournalStaff
from .proofs import proof_state

User = get_user_model()

STATUS_LABELS = {
    'pending': 'New', 'preparing': 'Preparing for review', 'in_review': 'In review',
    'with_editor': 'With editor', 'revision_requested': 'Revisions requested', 'revised': 'Revised',
    'approved': 'Accepted', 'awaiting_payment': 'Awaiting payment', 'published': 'Published',
    'rejected': 'Rejected',
}
FINAL = ('approved', 'awaiting_payment', 'published', 'rejected')
DECIDABLE = ('in_review', 'with_editor', 'revised')
REC_LABEL = dict(Assignment._meta.get_field('recommendation').choices)

# Filter tabs on the list. Each maps to a set of statuses.
TABS = {
    'active': ('pending', 'preparing', 'in_review', 'with_editor', 'revision_requested', 'revised',
               'approved', 'awaiting_payment'),
    'new': ('pending', 'preparing'),
    'review': ('in_review', 'with_editor'),
    'revisions': ('revision_requested', 'revised'),
    'accepted': ('approved', 'awaiting_payment'),
    'published': ('published',),
    'rejected': ('rejected',),
}


def log(submission, user, action, details=None):
    SubmissionLog.objects.create(submission=submission, user=user, action=action, details=details or {})


def _person(u):
    return (u.get_full_name() or u.email) if u else 'System'


def _reviews(sub):
    """Reviewer assignments that count (not withdrawn/declined)."""
    return [a for a in sub.assignments.all() if a.role == 'reviewer' and a.status != 'declined']


def _status_label(sub):
    if sub.status == 'pending' and sub.submission_fee_due:
        return 'Awaiting fee'
    if sub.status == 'approved' and sub.published_article_id:
        return 'In production'
    if sub.status == 'in_review':
        revs = _reviews(sub)
        if revs and all(a.status == 'completed' for a in revs):
            return 'Reviews in'
    return STATUS_LABELS.get(sub.status, sub.get_status_display())


class _WorkflowView(APIView):
    permission_classes = (IsAuthenticated, IsJournalStaff)
    journal_roles = WORKFLOW_ROLES

    def get_journal_for(self, obj):
        return obj.journal

    def load(self, request, pk, roles=None):
        sub = get_object_or_404(
            Submission.objects.select_related('journal', 'author', 'author__profile', 'published_article__issue')
            .prefetch_related('assignments__assigned_to', 'assignments__guest_reviewer', 'assignments__review_round'),
            pk=pk,
        )
        if not has_journal_role(request.user, sub.journal, roles=roles or WORKFLOW_ROLES):
            raise PermissionDenied('You do not have the editorial role this needs on this journal.')
        return sub


def _check_fee_settled(sub):
    if sub.submission_fee_due:
        raise ValidationError('The author hasn’t paid the processing fee yet. It has to be paid or waived first.')


# ------------------------------------------------------------------ list

class SubmissionList(_WorkflowView):
    def get(self, request):
        journals = journals_for(request.user, roles=WORKFLOW_ROLES)
        base = Submission.objects.filter(journal__in=journals)
        jid = request.query_params.get('journal')
        if jid and jid != 'all':
            base = base.filter(journal_id=jid)
        q = request.query_params.get('q', '').strip()
        if q:
            base = base.filter(Q(title__icontains=q) | Q(anonymized_identifier__icontains=q)
                               | Q(author__first_name__icontains=q) | Q(author__last_name__icontains=q)
                               | Q(author__email__icontains=q))
        by_status = dict(base.values_list('status').annotate(n=Count('pk')))
        counts = {k: sum(by_status.get(s, 0) for s in v) for k, v in TABS.items()}
        counts['all'] = sum(by_status.values())

        tab = request.query_params.get('tab', 'active')
        qs = base.filter(status__in=TABS[tab]) if tab in TABS else base
        qs = (qs.select_related('journal', 'author').prefetch_related('assignments', 'payments')
              .annotate(unread=Count('messages', filter=Q(messages__from_editor=False, messages__is_read=False)))
              .order_by('-updated_at' if tab != 'new' else 'submitted_at'))
        page = Paginator(qs, 25).get_page(request.query_params.get('page'))
        review_days = SiteSettings.load().review_days
        now = timezone.now()
        rows = []
        for s in page.object_list:
            revs = _reviews(s)
            rows.append({
                'id': s.pk, 'manuscript_id': s.anonymized_identifier, 'title': s.title or '(untitled)',
                'author': _person(s.author),
                'journal': {'id': s.journal_id, 'short_name': s.journal.short_name, 'color': s.journal.color},
                'status': s.status, 'status_label': _status_label(s),
                'submitted_at': s.submitted_at, 'updated_at': s.updated_at,
                'unread_messages': s.unread,
                'reviews': {
                    'done': sum(1 for a in revs if a.status == 'completed'), 'total': len(revs),
                    'overdue': sum(1 for a in revs if a.status == 'active'
                                   and a.assigned_at < now - timedelta(days=review_days)),
                },
            })
        return Response({'results': rows, 'counts': counts, 'page': page.number,
                         'pages': page.paginator.num_pages, 'total': page.paginator.count})


# ---------------------------------------------------------------- detail

def _version_row(v):
    return {
        'id': v.pk, 'number': v.version_number, 'notes': v.notes, 'uploaded_by': _person(v.uploaded_by),
        'uploaded_at': v.uploaded_at, 'is_review_copy': v.is_review_copy, 'is_final': v.is_final,
        'name': v.document.name.rsplit('/', 1)[-1],
        'url': reverse('download_document', args=[v.pk]),
    }


def _assignment_row(a, review_days):
    due = a.assigned_at + timedelta(days=review_days)
    return {
        'id': a.pk, 'kind': 'guest' if a.guest_reviewer_id else 'user',
        'reviewer_key': f'guest-{a.guest_reviewer_id}' if a.guest_reviewer_id else f'user-{a.assigned_to_id}',
        'name': a.reviewer_name, 'email': a.reviewer_email, 'role': a.role,
        'status': a.status, 'status_label': {'active': 'Reviewing', 'completed': 'Review in',
                                             'declined': 'Withdrawn'}.get(a.status, a.status),
        'round': a.review_round.number if a.review_round_id else None,
        'assigned_at': a.assigned_at, 'due_at': due, 'completed_at': a.completed_at,
        'overdue': a.status == 'active' and timezone.now() > due,
        'recommendation': a.recommendation, 'recommendation_label': REC_LABEL.get(a.recommendation, ''),
        'feedback': clean_html(a.feedback) if a.status == 'completed' else '',
        'amended_document_url': a.amended_document.url if a.amended_document else None,
        'blinded': a.blinded, 'notes': a.notes,
    }


def _detail(sub, user):
    rules = SiteSettings.load()
    j = sub.journal
    profile = getattr(sub.author, 'profile', None)
    versions = list(sub.document_versions.select_related('uploaded_by'))
    assignments = sorted(sub.assignments.all(), key=lambda a: a.assigned_at)
    revs = _reviews(sub)
    completed = [a for a in revs if a.status == 'completed']
    rnd = sub.current_round
    decide = has_journal_role(user, j, roles=DECISION_ROLES)
    produce = has_journal_role(user, j, roles=PRODUCTION_ROLES)
    has_copy = any(v.is_review_copy for v in versions)
    fee = sub.active_fee
    payments = list(sub.payments.order_by('-created_at'))
    unpaid = sub.submission_fee_due
    processing = sub.submission_fee_payments
    article = sub.published_article
    short = reviews_short(sub, rules)

    actions = {
        'upload_review_copy': not unpaid and sub.status not in FINAL and sub.status != 'revision_requested',
        'assign': has_copy and not unpaid and sub.status not in FINAL and sub.status != 'revision_requested',
        'request_revision': sub.status in DECIDABLE,
        'accept': decide and sub.status in DECIDABLE,
        'reject': decide and sub.status not in FINAL,
        'new_round': sub.status in ('revised', 'with_editor') and bool(completed),
        'share_reviews': bool(completed) and sub.status not in ('published', 'rejected'),
        'send_to_production': produce and sub.status in ('approved', 'awaiting_payment') and not article,
        'waive_fee': decide and bool(unpaid or (sub.requires_payment
                                                and sub.status in ('approved', 'awaiting_payment'))),
    }
    return {
        'id': sub.pk, 'manuscript_id': sub.anonymized_identifier, 'title': sub.title or '(untitled)',
        'status': sub.status, 'status_label': _status_label(sub),
        'journal': {'id': j.pk, 'short_name': j.short_name, 'name': j.name, 'color': j.color},
        'author': {'id': sub.author_id, 'name': _person(sub.author), 'email': sub.author.email,
                   'affiliation': getattr(profile, 'affiliation', '') or ''},
        'cover_letter': clean_html(sub.cover_letter), 'submitted_at': sub.submitted_at, 'updated_at': sub.updated_at,
        'original_url': sub.document.url if sub.document else None,
        'round': rnd.number if rnd else None,
        'versions': [_version_row(v) for v in versions],
        'has_review_copy': has_copy,
        'assignments': [_assignment_row(a, rules.review_days) for a in assignments if a.role == 'reviewer'],
        'reviewers_target': rules.reviewers_per_manuscript,
        'reviews_short': short,
        'log': [{'action': entry.action, 'by': _person(entry.user) if entry.user_id else 'Reviewer / system',
                 'at': entry.timestamp, 'details': entry.details}
                for entry in sub.logs.select_related('user').order_by('-timestamp')[:40]],
        'fee': {
            'amount': f'{fee.currency} {fee.amount:,.2f}' if fee else None,
            'settled': sub.is_paid,
            'processing': ({'amount': f'{processing[0].currency} {processing[0].amount:,.2f}', 'settled': not unpaid}
                           if processing else None),
            'payments': [{'kind': p.get_kind_display(), 'status': p.get_status_display(), 'amount': f'{p.currency} {p.amount:,.2f}',
                          'at': p.created_at} for p in payments],
        },
        'article': ({'id': article.pk, 'title': article.title, 'status': article.status,
                     'issue': (f'Vol. {article.issue.volume}' + (f', No. {article.issue.number}' if article.issue.number else ''))
                     if article.issue_id else None,
                     'issue_id': article.issue_id, 'proof': proof_state(article)} if article else None),
        'actions': actions,
    }


class SubmissionDetail(_WorkflowView):
    def get(self, request, pk):
        return Response(_detail(self.load(request, pk), request.user))


# ------------------------------------------------------------ review copy

class ReviewCopyUpload(_WorkflowView):
    def post(self, request, pk):
        sub = self.load(request, pk)
        doc = request.FILES.get('document')
        if not doc:
            raise ValidationError({'document': 'Choose the de-identified file to upload.'})
        ext = doc.name.rsplit('.', 1)[-1].lower() if '.' in doc.name else ''
        if ext not in ('doc', 'docx', 'pdf'):
            raise ValidationError({'document': 'Upload a Word document or PDF.'})
        if doc.size > 20 * 1024 * 1024:
            raise ValidationError({'document': 'The file must be 20 MB or smaller.'})
        if sub.status in FINAL or sub.status == 'revision_requested':
            raise ValidationError('A review copy can’t be added at this stage.')
        _check_fee_settled(sub)
        with transaction.atomic():
            v = DocumentVersion.objects.create(
                submission=sub, uploaded_by=request.user, document=doc, is_review_copy=True,
                notes=(request.data.get('notes') or '').strip() or 'Review-ready copy prepared by editor',
            )
            if sub.current_round is None:
                sub.open_new_round(opened_by=request.user)
            if sub.status == 'pending':
                sub.status = 'preparing'
                sub.save(update_fields=['status', 'updated_at'])
            log(sub, request.user, 'Review copy prepared', {'version': v.version_number})
        return Response(_detail(self.load(request, pk), request.user), status=201)


# -------------------------------------------------------------- reviewers

class ReviewerOptions(_WorkflowView):
    """The pool, ranked for this manuscript: this journal and free reviewers first."""

    def get(self, request, pk):
        from .reviewers import _assignments_by, _guest_row, _pool_users, _user_row, max_active_reviews
        sub = self.load(request, pk)
        cap = max_active_reviews()
        users = list(_pool_users())
        guests = list(GuestReviewer.objects.prefetch_related('journals'))
        ua = _assignments_by('assigned_to', [u.pk for u in users])
        ga = _assignments_by('guest_reviewer', [g.pk for g in guests])
        rows = [_user_row(u, ua.get(u.pk, []), cap=cap) for u in users]
        rows += [_guest_row(g, ga.get(g.pk, []), cap=cap) for g in guests]
        on_this = {(a.guest_reviewer_id and f'guest-{a.guest_reviewer_id}') or f'user-{a.assigned_to_id}'
                   for a in sub.assignments.all() if a.role == 'reviewer' and a.status != 'declined'}
        for r in rows:
            r['for_journal'] = any(j['id'] == sub.journal_id for j in r['journals'])
            r['already_assigned'] = r['key'] in on_this
            r['is_author'] = r['kind'] == 'user' and r['id'] == sub.author_id
        rank = {'ok': 0, 'full': 1, 'leave': 2, 'inactive': 3}
        rows.sort(key=lambda r: (r['is_author'] or r['already_assigned'], not r['for_journal'],
                                 rank[r['status']], r['name'].lower()))
        return Response(rows)


def _review_url(request, a):
    if a.guest_reviewer_id:
        return request.build_absolute_uri(reverse('guest_work_on_submission', args=[a.submission_id, a.access_token]))
    return request.build_absolute_uri(reverse('work_on_submission', args=[a.submission_id]))


def _due_text(a, rules):
    due = timezone.localtime(a.assigned_at + timedelta(days=rules.review_days)).date()
    return f'Please submit your review by {emails.long_date(due)}.'


class AssignReviewer(_WorkflowView):
    """``{"reviewer": "user-12" | "guest-3", "notes": "", "blinded": true, "override": false}``"""

    def post(self, request, pk):
        from .reviewers import _assignments_by, _stats, max_active_reviews
        sub = self.load(request, pk)
        if not sub.has_review_copy:
            raise ValidationError('Upload a review copy first. Reviewers must never receive the author’s original.')
        if sub.status in FINAL or sub.status == 'revision_requested':
            raise ValidationError('Reviewers can’t be assigned at this stage.')
        _check_fee_settled(sub)
        key = str(request.data.get('reviewer', ''))
        kind, _, rid = key.partition('-')
        if kind == 'user':
            person = get_object_or_404(User, pk=rid, is_active=True)
            if person.pk == sub.author_id:
                raise ValidationError('The author can’t review their own manuscript.')
            leave = getattr(getattr(person, 'profile', None), 'on_leave_until', None)
            existing = sub.assignments.filter(assigned_to=person, role='reviewer').exclude(status='declined')
            active = _stats(_assignments_by('assigned_to', [person.pk]).get(person.pk, []))[0]
        elif kind == 'guest':
            person = get_object_or_404(GuestReviewer, pk=rid)
            if not person.is_active:
                raise ValidationError(f'{person.get_full_name()} is marked inactive.')
            leave = person.on_leave_until
            existing = sub.assignments.filter(guest_reviewer=person, role='reviewer').exclude(status='declined')
            active = _stats(_assignments_by('guest_reviewer', [person.pk]).get(person.pk, []))[0]
        else:
            raise ValidationError({'reviewer': 'Choose a reviewer.'})
        if existing.filter(review_round=sub.current_round).exists() or existing.filter(status='active').exists():
            raise ValidationError('This reviewer is already assigned to this manuscript.')

        override = bool(request.data.get('override'))
        cap = max_active_reviews()
        if not override:
            if leave and leave >= timezone.localdate():
                raise ValidationError({'code': 'on_leave', 'detail': f'{emails.person(person)} is on leave until '
                                                                     f'{emails.long_date(leave)}.'})
            if active >= cap:
                raise ValidationError({'code': 'at_capacity', 'detail': f'{emails.person(person)} already has '
                                                                        f'{active} active reviews (limit {cap}).'})

        notes = (request.data.get('notes') or '').strip()
        with transaction.atomic():
            a = Assignment.objects.create(
                submission=sub, role='reviewer', assigned_by=request.user, notes=notes,
                blinded=bool(request.data.get('blinded', True)),
                assigned_to=person if kind == 'user' else None,
                guest_reviewer=person if kind == 'guest' else None,
                review_round=sub.current_round or sub.open_new_round(opened_by=request.user),
            )
            if sub.status in ('pending', 'preparing', 'revised'):
                sub.status = 'in_review'
                sub.save(update_fields=['status', 'updated_at'])
            log(sub, request.user, 'Assigned to Reviewer',
                {'assigned_to': person.email, 'role': 'reviewer', 'guest': kind == 'guest'})

        rules = SiteSettings.load()
        sent = emails.send_templated_email(
            'guest_assignment' if kind == 'guest' else 'review_assignment', [person.email], {
                **emails.submission_context(sub, request),
                'reviewer_name': emails.person(person),
                'deadline': _due_text(a, rules),
                'editor_note': emails.note(notes, 'Notes from the editor:'),
                'review_url': _review_url(request, a),
            }, journal=sub.journal)
        data = _detail(self.load(request, pk), request.user)
        data['email_sent'] = sent
        return Response(data, status=201)


class _AssignmentView(_WorkflowView):
    def load_assignment(self, request, pk):
        a = get_object_or_404(Assignment.objects.select_related('submission__journal', 'guest_reviewer', 'assigned_to'),
                              pk=pk, role='reviewer')
        if not has_journal_role(request.user, a.submission.journal, roles=WORKFLOW_ROLES):
            raise PermissionDenied()
        return a


class WithdrawReviewer(_AssignmentView):
    def post(self, request, pk):
        a = self.load_assignment(request, pk)
        if a.status != 'active':
            raise ValidationError('Only a review still in progress can be withdrawn.')
        a.status = 'declined'
        a.save(update_fields=['status'])
        log(a.submission, request.user, 'Reviewer withdrawn', {'reviewer': a.reviewer_email})
        return Response(_detail(self.load(request, a.submission_id), request.user))


class RemindReviewer(_AssignmentView):
    def post(self, request, pk):
        a = self.load_assignment(request, pk)
        if a.status != 'active':
            raise ValidationError('This review is no longer in progress.')
        sub = a.submission
        rules = SiteSettings.load()
        ok = emails.send_templated_email('review_reminder', [a.reviewer_email], {
            **emails.submission_context(sub, request),
            'reviewer_name': a.reviewer_name,
            'assigned_on': emails.long_date(timezone.localtime(a.assigned_at).date()),
            'deadline': _due_text(a, rules), 'review_url': _review_url(request, a),
        }, journal=sub.journal)
        if not ok:
            raise ValidationError('The reminder could not be sent. Check Site settings → Email, or whether the '
                                  'reminder template is switched off.')
        log(sub, request.user, 'Reviewer reminded', {'reviewer': a.reviewer_email})
        return Response({'sent_to': a.reviewer_email})


# -------------------------------------------------------------- decisions

def reviews_short(sub, rules):
    """How many more reviews a decision needs, when the journal enforces a minimum."""
    if not rules.require_min_reviews:
        return 0
    done = [a for a in _reviews(sub) if a.status == 'completed']
    return max(0, rules.reviewers_per_manuscript - len(done))


def _check_enough_reviews(sub):
    n = reviews_short(sub, SiteSettings.load())
    if n:
        raise ValidationError(f'{n} more review{"s are" if n != 1 else " is"} needed before this decision. '
                              'Super admins can change the rule in Site settings.')


class Decide(_WorkflowView):
    """``{"decision": "revise" | "accept" | "reject" | "new_round", "notes": ""}``"""

    def post(self, request, pk):
        sub = self.load(request, pk)
        decision = request.data.get('decision')
        notes = (request.data.get('notes') or '').strip()
        ctx = emails.submission_context(sub, request)
        decider = has_journal_role(request.user, sub.journal, roles=DECISION_ROLES)
        if decision != 'reject':
            _check_fee_settled(sub)

        if decision == 'revise':
            if sub.status not in DECIDABLE:
                raise ValidationError('Revisions can’t be requested at this stage.')
            if not notes:
                raise ValidationError({'notes': 'Tell the author what to change.'})
            _check_enough_reviews(sub)
            sub.status = 'revision_requested'
            sub.save(update_fields=['status', 'updated_at'])
            log(sub, request.user, 'Revision requested', {'notes': notes})
            emails.send_templated_email('revision_requested', [sub.author.email], {
                **ctx, 'editor_note': emails.note(notes),
                'revision_due': emails.days_from_now(SiteSettings.load().revision_days)}, journal=sub.journal)
            message = 'Revisions requested. The author has been emailed.'
        elif decision == 'accept':
            if not decider:
                raise PermissionDenied('Only the Editor-in-Chief can accept a manuscript.')
            if sub.status not in DECIDABLE:
                raise ValidationError('This manuscript can’t be accepted at this stage.')
            _check_enough_reviews(sub)
            sub.status = 'approved'
            sub.save(update_fields=['status', 'updated_at'])
            log(sub, request.user, 'Submission approved', {'notes': notes})
            emails.send_templated_email('decision_accepted', [sub.author.email], ctx, journal=sub.journal)
            message = 'Accepted. The author has been emailed.'
        elif decision == 'reject':
            if not decider:
                raise PermissionDenied('Only the Editor-in-Chief can reject a manuscript.')
            if sub.status in FINAL:
                raise ValidationError('This manuscript already has a final decision.')
            with transaction.atomic():
                sub.status = 'rejected'
                sub.save(update_fields=['status', 'updated_at'])
                sub.assignments.filter(status='active').update(status='declined')
                log(sub, request.user, 'Submission rejected', {'reason': notes})
            emails.send_templated_email('decision_rejected', [sub.author.email],
                                        {**ctx, 'editor_note': emails.note(notes)}, journal=sub.journal)
            message = 'Rejected. The author has been emailed.'
        elif decision == 'new_round':
            if sub.status not in ('revised', 'with_editor'):
                raise ValidationError('A new round opens once the author has revised.')
            rnd = sub.open_new_round(opened_by=request.user)
            sub.status = 'preparing'
            sub.save(update_fields=['status', 'updated_at'])
            log(sub, request.user, f'Opened review round {rnd.number}', {'round': rnd.number})
            message = f'Round {rnd.number} opened. Upload a review copy of the revised manuscript, then assign reviewers.'
        else:
            raise ValidationError({'decision': 'Choose revise, accept, reject or new_round.'})
        return Response({'message': message, 'submission': _detail(self.load(request, pk), request.user)})


class ShareReviews(_WorkflowView):
    def post(self, request, pk):
        sub = self.load(request, pk)
        done = [a for a in _reviews(sub) if a.status == 'completed']
        if not done:
            raise ValidationError('No completed reviews to share yet.')
        blocks = []
        for i, a in enumerate(done, 1):
            block = f"Reviewer {i} — {REC_LABEL.get(a.recommendation, 'No recommendation')}\n" \
                    f"{plain_paragraphs(a.feedback) or 'No written feedback provided.'}"
            if a.amended_document:
                block += '\n(An annotated copy of your manuscript is available on your submission page.)'
            blocks.append(block)
        ok = emails.send_templated_email('reviews_shared', [sub.author.email], {
            **emails.submission_context(sub, request), 'reviews': '\n\n'.join(blocks)}, journal=sub.journal)
        if not ok:
            raise ValidationError('The email could not be sent.')
        log(sub, request.user, 'Feedback shared with author', {'reviewers_count': len(done)})
        return Response({'message': f'Shared {len(done)} review{"s" if len(done) != 1 else ""} with the author.'})


class WaiveFee(_WorkflowView):
    journal_roles = DECISION_ROLES

    def post(self, request, pk):
        from ..payment_views import _new_reference, _pending_payment, announce_submission
        sub = self.load(request, pk, roles=DECISION_ROLES)
        processing = sub.submission_fee_due
        if not processing and not sub.requires_payment:
            raise ValidationError('There is no fee to waive.')
        reason = (request.data.get('reason') or '').strip()
        if not reason:
            raise ValidationError({'reason': 'Give a reason for the waiver; it is kept in the record.'})
        fee = sub.active_fee
        with transaction.atomic():
            p = processing or _pending_payment(sub) or Payment.objects.create(
                submission=sub, author=sub.author, amount=fee.amount, currency=fee.currency,
                reference=_new_reference())
            p.status, p.waived_by, p.waiver_reason = 'waived', request.user, reason
            p.save()
            if sub.status == 'awaiting_payment':
                sub.status = 'approved'
                sub.save(update_fields=['status', 'updated_at'])
            log(sub, request.user, f'{p.get_kind_display()} waived', {'reason': reason})
        if processing:
            announce_submission(sub, request)
        return Response(_detail(self.load(request, pk, roles=DECISION_ROLES), request.user))


# ------------------------------------------------------------- production

class SendToProduction(_WorkflowView):
    """Create the article in a draft issue. ``{"issue": id}``.

    If the journal charges a fee that isn't settled, the author is asked to pay
    instead and nothing is created yet.
    """
    journal_roles = PRODUCTION_ROLES

    def post(self, request, pk):
        sub = self.load(request, pk, roles=PRODUCTION_ROLES)
        if sub.status not in ('approved', 'awaiting_payment') or sub.published_article_id:
            raise ValidationError('Only an accepted manuscript that isn’t in production yet can be sent.')
        if sub.requires_payment:
            from ..payment_views import ensure_payment_requested
            ensure_payment_requested(sub, request)
            return Response({'awaiting_payment': True,
                             'message': 'This journal charges a fee. The author has been asked to pay; send it to '
                                        'production once payment clears, or waive the fee.',
                             'submission': _detail(self.load(request, pk, roles=PRODUCTION_ROLES), request.user)})
        issue = get_object_or_404(Issue, pk=request.data.get('issue') or 0)
        if issue.journal_id != sub.journal_id:
            raise ValidationError({'issue': 'Choose an issue of the same journal.'})
        if issue.is_published:
            raise ValidationError({'issue': 'Choose a draft issue. Published issues can’t take new articles.'})

        latest = sub.document_versions.filter(is_review_copy=False).order_by('-version_number').first()
        source = latest.document if latest else sub.document
        meta = {}
        try:
            from ..submission_views import extract_document_content
            with source.open('rb') as fh:
                meta = extract_document_content(fh) if source.name.lower().endswith('.docx') else {}
        except Exception:
            meta = {}
        profile = getattr(sub.author, 'profile', None)
        with transaction.atomic():
            article = Article.objects.create(
                title=sub.title or meta.get('title') or sub.anonymized_identifier,
                abstract=clean_html(meta.get('abstract', '')), keywords=(meta.get('keywords') or '')[:255], content='',
                author=sub.author, journal=sub.journal, issue=issue, status='accepted',
                final_document=source.name if source else None,
                extracted_citations=meta.get('citations', ''),
            )
            ArticleAuthor.objects.create(
                article=article, name=_person(sub.author), email=sub.author.email,
                affiliation=getattr(profile, 'affiliation', '') or '', is_corresponding=True, order=0)
            sub.published_article = article
            sub.save(update_fields=['published_article', 'updated_at'])
            log(sub, request.user, 'Sent to production',
                {'article_id': article.pk, 'issue': f'Vol. {issue.volume}, No. {issue.number}'})
        return Response({'message': 'Added to the issue as a draft article. Upload its PDF in Volumes & issues.',
                         'article_id': article.pk, 'issue_id': issue.pk,
                         'submission': _detail(self.load(request, pk, roles=PRODUCTION_ROLES), request.user)})


class DraftIssues(_WorkflowView):
    def get(self, request, pk):
        sub = self.load(request, pk)
        return Response([
            {'id': i.pk, 'label': f'Vol. {i.volume}' + (f', No. {i.number}' if i.number else '') + f' ({i.year})',
             'title': i.title, 'articles': i.articles.count()}
            for i in Issue.objects.filter(journal=sub.journal, is_published=False).order_by('-year', '-volume', '-number')
        ])


def mark_published(articles, user=None):
    """Called when an issue is published: close out the source submissions."""
    subs = Submission.objects.filter(published_article__in=articles).exclude(status='published')
    for sub in subs:
        sub.status = 'published'
        sub.save(update_fields=['status', 'updated_at'])
        log(sub, user, 'Article published', {'article_id': sub.published_article_id})


# --------------------------------------------------------------- messages

class Threads(_WorkflowView):
    def get(self, request, pk):
        from .. import messaging
        return Response(messaging.threads_for_editor(self.load(request, pk)))


class ThreadMessages(_WorkflowView):
    def _check(self, request, pk, key):
        from .. import messaging
        sub = self.load(request, pk)
        if not messaging.can_editor_open(sub, key):
            raise ValidationError('No such conversation on this manuscript.')
        return sub

    def get(self, request, pk, key):
        from .. import messaging
        sub = self._check(request, pk, key)
        return Response(messaging.message_rows(sub, key, viewer_is_editor=True))

    def post(self, request, pk, key):
        from .. import messaging
        sub = self._check(request, pk, key)
        content = (request.data.get('content') or '').strip()
        attachment = request.FILES.get('attachment')
        if not content and not attachment:
            raise ValidationError({'content': 'Write a message.'})
        err = messaging.validate_attachment(attachment)
        if err:
            raise ValidationError({'attachment': err})
        messaging.post(sub, key, content, request, user=request.user, from_editor=True, attachment=attachment)
        return Response(messaging.message_rows(sub, key, viewer_is_editor=True), status=201)
