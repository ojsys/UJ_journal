"""API behind the React account pages: sign-in, authors and reviewers.

Three kinds of visitor use these endpoints:

* anyone: sign in, register, reset a password, apply to review;
* a signed-in author or reviewer: their own submissions and assignments only;
* a guest reviewer, identified by the token in their emailed link.

Nothing here lets anyone see another person's work. Reviewers only ever get
review copies, and authors see reviews only once the editors share them or
reach a decision, with reviewers numbered rather than named.
"""
import logging
from datetime import timedelta

from django.contrib.auth import authenticate, get_user_model, login, update_session_auth_hash
from django.contrib.auth.forms import PasswordChangeForm, PasswordResetForm, SetPasswordForm
from django.contrib.auth.tokens import default_token_generator
from django.db import transaction
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.urls import reverse
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_protect
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme, urlsafe_base64_decode
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .. import emails, google_auth, messaging
from ..models import (
    Assignment, ChecklistResponse, Department, DocumentVersion, GuestReviewer, Journal, Payment, SiteSettings,
    Submission, SubmissionLog, SubmissionMessage,
)
from ..payment_views import announce_submission, request_submission_fee
from ..sanitize import clean_html, text_length
from .proofs import answer_proof, author_proof
from .public import journal_tag

logger = logging.getLogger('journalapp')
User = get_user_model()

WORD = ('doc', 'docx')
MAX_MANUSCRIPT = 10 * 1024 * 1024
MAX_REVIEW_FILE = 20 * 1024 * 1024
REC_CHOICES = [
    ('approve', 'Accept as it is'), ('minor_revision', 'Minor revisions'),
    ('major_revision', 'Major revisions'), ('reject', 'Reject'),
]
REC_LABEL = dict(REC_CHOICES)


def _errors(form):
    """A Django form's errors in DRF's ``{field: [messages]}`` shape."""
    return {k: [str(m) for m in v] for k, v in form.errors.items()}


def _check_file(f, field, exts, limit):
    if not f:
        return
    ext = f.name.rsplit('.', 1)[-1].lower() if '.' in f.name else ''
    if ext not in exts:
        raise ValidationError({field: f'Upload a {" or ".join("." + e for e in exts)} file.'})
    if f.size > limit:
        raise ValidationError({field: f'The file must be {limit // (1024 * 1024)} MB or smaller.'})


# DRF only checks CSRF for signed-in users. These views take posts from people
# who aren't signed in yet, so they check it themselves.
csrf_checked = method_decorator(csrf_protect, name='dispatch')


def _log(sub, user, action, details=None):
    SubmissionLog.objects.create(submission=sub, user=user, action=action, details=details or {})


# ===================================================================== auth

@csrf_checked
class Login(APIView):
    permission_classes = (AllowAny,)

    def post(self, request):
        email = (request.data.get('email') or '').strip()
        password = request.data.get('password') or ''
        user = authenticate(request, email=email, password=password) or \
            authenticate(request, username=email, password=password)
        if user is None:
            raise ValidationError({'detail': 'That email and password don’t match an account.'})
        link = google_auth.take_pending_link(request)
        login(request, user)
        google_auth.finish_link(link, user)
        if not request.data.get('remember'):
            request.session.set_expiry(0)           # until the browser closes
        return Response({'redirect': safe_next(request, request.data.get('next'), user)})


def landing_for(user):
    from ..middleware import is_staff_member
    return '/console/' if is_staff_member(user) else '/dashboard/'


def safe_next(request, nxt, user):
    """Only follow ``next`` to a path on this site (never another domain)."""
    if nxt and url_has_allowed_host_and_scheme(nxt, allowed_hosts={request.get_host()},
                                                require_https=request.is_secure()):
        return nxt
    return landing_for(user)


@csrf_checked
class Register(APIView):
    permission_classes = (AllowAny,)

    def get(self, request):
        return Response({'departments': list(Department.objects.order_by('name').values('id', 'name'))})

    def post(self, request):
        from ..forms import UserRegisterForm
        data = {k: request.data.get(k, '') for k in ('first_name', 'last_name', 'email', 'department')}
        data['password1'] = data['password2'] = request.data.get('password', '')
        form = UserRegisterForm(data)
        form.fields['department'].required = False      # authors come from everywhere
        if not form.is_valid():
            errs = _errors(form)
            if 'password2' in errs:
                errs['password'] = errs.pop('password2')
            raise ValidationError(errs)
        user = form.save()
        try:
            from ..views import send_welcome_email
            send_welcome_email(request, user)
        except Exception:
            logger.error('Welcome email failed', exc_info=True)
        login(request, user, backend='django.contrib.auth.backends.ModelBackend')
        return Response({'redirect': safe_next(request, request.data.get('next'), user)}, status=201)


class TemplatedResetForm(PasswordResetForm):
    """Django's reset form, but sending our editable ``password_reset`` email."""

    def get_users(self, email):
        # Django skips accounts without a password. Ours are people who were invited or
        # joined with Google; the emailed link is how they set one.
        return User.objects.filter(email__iexact=email, is_active=True)

    def send_mail(self, subject_template_name, email_template_name, context, from_email, to_email,
                  html_email_template_name=None):
        user = context['user']
        emails.send_templated_email('password_reset', [to_email], {
            'user_name': user.first_name or user.email,
            'reset_url': f"{context['protocol']}://{context['domain']}"
                         + reverse('password_reset_confirm', args=[context['uid'], context['token']]),
        })


@csrf_checked
class PasswordReset(APIView):
    permission_classes = (AllowAny,)

    def post(self, request):
        form = TemplatedResetForm({'email': request.data.get('email', '')})
        if not form.is_valid():
            raise ValidationError(_errors(form))
        form.save(request=request, use_https=request.is_secure(), domain_override=request.get_host())
        # Same answer whether or not the address has an account, so nobody can probe for them.
        return Response({'detail': 'sent'})


@csrf_checked
class PasswordResetConfirm(APIView):
    permission_classes = (AllowAny,)

    def _user(self, uid, token):
        try:
            user = User.objects.get(pk=urlsafe_base64_decode(uid).decode())
        except (TypeError, ValueError, OverflowError, User.DoesNotExist):
            return None
        return user if default_token_generator.check_token(user, token) else None

    def get(self, request, uid, token):
        return Response({'valid': self._user(uid, token) is not None})

    def post(self, request, uid, token):
        user = self._user(uid, token)
        if user is None:
            raise ValidationError({'detail': 'This reset link has expired or was already used. Ask for a new one.'})
        pw = request.data.get('password', '')
        form = SetPasswordForm(user, {'new_password1': pw, 'new_password2': pw})
        if not form.is_valid():
            raise ValidationError({'password': _errors(form).get('new_password2') or _errors(form).get('new_password1')})
        form.save()
        link = google_auth.take_pending_link(request)
        google_auth.finish_link(link, user)
        login(request, user, backend='django.contrib.auth.backends.ModelBackend')
        return Response({'redirect': landing_for(user)})


# ================================================================== profile

class Profile(APIView):
    permission_classes = (IsAuthenticated,)

    def _data(self, u):
        p = u.profile
        pic = None
        if p.profile_picture:
            try:
                pic = p.profile_picture.url
            except ValueError:
                pic = None
        return {
            'first_name': u.first_name, 'last_name': u.last_name, 'email': u.email,
            'department': p.department_id, 'affiliation': p.affiliation, 'bio': clean_html(p.bio),
            'expertise_areas': p.expertise_areas, 'picture': pic,
            'has_password': u.has_usable_password(), 'google_linked': bool(u.google_sub),
            'departments': list(Department.objects.order_by('name').values('id', 'name')),
        }

    def get(self, request):
        return Response(self._data(request.user))

    def patch(self, request):
        u, p = request.user, request.user.profile
        d = request.data
        errors = {}
        for f in ('first_name', 'last_name'):
            if f in d:
                v = (d.get(f) or '').strip()
                if not v:
                    errors[f] = ['Required.']
                setattr(u, f, v[:30])
        if 'email' in d:
            email = (d.get('email') or '').strip().lower()
            if not email or '@' not in email:
                errors['email'] = ['Enter a valid email address.']
            elif User.objects.filter(email__iexact=email).exclude(pk=u.pk).exists():
                errors['email'] = ['Another account already uses this email.']
            u.email = email
        if errors:
            raise ValidationError(errors)
        if 'department' in d:
            p.department_id = d.get('department') or None
        for f in ('affiliation', 'expertise_areas'):
            if f in d:
                setattr(p, f, d.get(f) or '')
        if 'bio' in d:
            p.bio = clean_html(d.get('bio'))
        if request.FILES.get('picture'):
            pic = request.FILES['picture']
            if pic.size > 2 * 1024 * 1024 or not pic.content_type.startswith('image/'):
                raise ValidationError({'picture': 'Upload an image of 2 MB or less.'})
            p.profile_picture = pic
        elif d.get('remove_picture') in ('1', 'true', True):
            p.profile_picture = None
        u.save()
        p.save()
        return Response(self._data(u))


class ChangePassword(APIView):
    permission_classes = (IsAuthenticated,)

    def post(self, request):
        pw = request.data.get('new_password', '')
        form = PasswordChangeForm(request.user, {
            'old_password': request.data.get('old_password', ''), 'new_password1': pw, 'new_password2': pw})
        if not form.is_valid():
            e = _errors(form)
            raise ValidationError({'old_password': e.get('old_password'),
                                   'new_password': e.get('new_password2') or e.get('new_password1')})
        form.save()
        update_session_auth_hash(request, form.user)
        return Response({'detail': 'Password changed.'})


# ================================================================== authors

AUTHOR_STATUS = {
    'pending': ('Received', 1), 'preparing': ('Under review', 2), 'in_review': ('Under review', 2),
    'with_editor': ('Under review', 2), 'revision_requested': ('Revisions requested', 2),
    'revised': ('Revised, with the editors', 2), 'approved': ('Accepted', 3),
    'awaiting_payment': ('Accepted, fee due', 3), 'published': ('Published', 4), 'rejected': ('Not accepted', 3),
}
REVIEWS_VISIBLE = ('revision_requested', 'revised', 'approved', 'awaiting_payment', 'published', 'rejected')


def author_status(sub):
    label, step = AUTHOR_STATUS.get(sub.status, (sub.get_status_display(), 1))
    if sub.submission_fee_due:
        label = 'Processing fee due'
    if sub.status == 'approved' and sub.requires_payment:
        label = 'Accepted, fee due'
    return label, step


def _fee(sub):
    from .. import paystack
    fee = sub.active_fee
    paid = sub.is_paid
    pays = list(sub.payments.filter(kind=Payment.PUBLICATION).order_by('-created_at').values('status', 'created_at')[:1])
    return {
        'amount': f'{fee.currency} {fee.amount:,.2f}' if fee else None,
        'settled': paid,
        'can_pay': bool(fee) and not paid and sub.status in ('approved', 'awaiting_payment') and paystack.is_configured(),
        'last_status': pays[0]['status'] if pays else None,
        'pay_url': reverse('pay_submission', args=[sub.pk]),
    }


def _processing_fee(sub):
    from .. import paystack
    rows = sub.submission_fee_payments
    if not rows:
        return None
    due = sub.submission_fee_due
    return {'amount': f'{rows[0].currency} {rows[0].amount:,.2f}', 'settled': any(p.status in Payment.SETTLED for p in rows),
            'can_pay': bool(due) and paystack.is_configured(), 'pay_url': reverse('pay_submission', args=[sub.pk])}


#: Log entries an author may see, in their words. Everything else (who reviews, what
#: they recommended, internal notes) stays with the editors.
TIMELINE = {
    'Submission created': 'Submitted', 'Processing fee paid': 'Processing fee paid',
    'Processing fee waived': 'Processing fee waived', 'Review copy prepared': 'Checked by the editors',
    'Assigned to Reviewer': 'Sent to peer reviewers', 'Revision requested': 'Revisions requested',
    'Revised document submitted': 'Your revision received', 'Submission approved': 'Accepted',
    'Submission rejected': 'Not accepted', 'Publication fee paid': 'Publication fee paid',
    'Publication fee waived': 'Publication fee waived', 'Sent to production': 'In production',
    'Article published': 'Published',
}


def _timeline(sub):
    out = [{'label': 'Submitted', 'at': sub.submitted_at}]
    for action, at in sub.logs.order_by('timestamp', 'pk').values_list('action', 'timestamp'):
        label = TIMELINE.get(action)
        if label and label != 'Submitted' and label != out[-1]['label']:
            out.append({'label': label, 'at': at})
    return out


def _reviews_for_author(sub):
    shared = sub.logs.filter(action='Feedback shared with author').exists()
    if not (shared or sub.status in REVIEWS_VISIBLE):
        return None
    done = sub.assignments.filter(role='reviewer', status='completed').order_by('completed_at')
    return [{
        'n': i, 'recommendation': REC_LABEL.get(a.recommendation, 'No recommendation'),
        'feedback': clean_html(a.feedback), 'completed_at': a.completed_at,
        'annotated_url': (reverse('api_author_annotated', args=[sub.pk, a.pk]) if a.amended_document else None),
    } for i, a in enumerate(done, 1)]


def _revision_request(sub):
    if sub.status != 'revision_requested':
        return None
    log = sub.logs.filter(action='Revision requested').order_by('-timestamp').first()
    due = None
    if log:
        due = (log.timestamp + timedelta(days=SiteSettings.load().revision_days)).date()
    return {'notes': (log.details or {}).get('notes', '') if log else '', 'requested_at': log.timestamp if log else None,
            'due': due}


def author_row(sub):
    label, step = author_status(sub)
    unread = sub.messages.filter(thread=SubmissionMessage.THREAD_AUTHOR, from_editor=True, is_read=False).count()
    proof = author_proof(sub) if sub.status != 'published' else None
    proof_waiting = bool(proof) and proof['status'] == 'sent'
    if proof_waiting:
        label = 'Proof to check'
    fee_due = ('processing' if sub.submission_fee_due else
               'publication' if sub.status in ('approved', 'awaiting_payment') and sub.requires_payment else None)
    return {
        'id': sub.pk, 'manuscript_id': sub.anonymized_identifier, 'title': sub.title,
        'journal': journal_tag(sub.journal), 'status': sub.status, 'status_label': label, 'step': step,
        'submitted_at': sub.submitted_at, 'updated_at': sub.updated_at,
        'proof_waiting': proof_waiting,
        'fee_due': fee_due,
        'needs_action': bool(proof_waiting or sub.status == 'revision_requested' or fee_due),
        'unread_messages': unread,
    }


class AuthorSubmissions(APIView):
    permission_classes = (IsAuthenticated,)

    def get(self, request):
        subs = Submission.objects.filter(author=request.user).select_related('journal').order_by('-submitted_at')
        return Response([author_row(s) for s in subs])

    def post(self, request):
        d = request.data
        journal = Journal.objects.filter(pk=d.get('journal'), is_active=True).first()
        if not journal:
            raise ValidationError({'journal': 'Choose a journal.'})
        doc = request.FILES.get('document')
        if not doc:
            raise ValidationError({'document': 'Upload your manuscript.'})
        _check_file(doc, 'document', WORD, MAX_MANUSCRIPT)
        ticked = {int(x) for x in request.data.getlist('checklist') if str(x).isdigit()} \
            if hasattr(request.data, 'getlist') else set(map(int, d.get('checklist') or []))
        items = list(journal.checklist_items.filter(is_active=True))
        missing = [i.text for i in items if i.required and i.pk not in ticked]
        if missing:
            raise ValidationError({'checklist': 'Confirm every required item before submitting.'})
        title = (d.get('title') or '').strip() or doc.name.rsplit('.', 1)[0].replace('_', ' ').replace('-', ' ')
        with transaction.atomic():
            sub = Submission.objects.create(author=request.user, journal=journal, document=doc,
                                            title=title[:300], cover_letter=clean_html(d.get('cover_letter')))
            ChecklistResponse.objects.bulk_create([
                ChecklistResponse(submission=sub, item=i, item_text=i.text, checked=i.pk in ticked) for i in items])
            DocumentVersion.objects.create(submission=sub, uploaded_by=request.user, document=sub.document,
                                           version_number=1, notes='Initial submission')
            _log(sub, request.user, 'Submission created', {'title': sub.title})
            request_submission_fee(sub)
        announce_submission(sub, request)
        return Response(author_row(sub), status=201)


class SubmitOptions(APIView):
    """Journals open for submission, each with its checklist and fee."""
    permission_classes = (AllowAny,)

    def get(self, request):
        out = []
        for j in Journal.objects.filter(is_active=True).order_by('order', 'name').prefetch_related('checklist_items'):
            fee = getattr(j, 'fee', None)
            out.append({
                'id': j.pk, **journal_tag(j), 'tagline': j.tagline,
                'fee': f'{fee.currency} {fee.amount:,.2f}' if fee and fee.is_active and fee.amount else None,
                'submission_fee': f'{fee.currency} {fee.submission_charge:,.2f}' if fee and fee.submission_charge else None,
                'checklist': [{'id': c.pk, 'text': c.text, 'help_text': c.help_text, 'required': c.required}
                              for c in j.checklist_items.all() if c.is_active],
            })
        return Response(out)


class AuthorSubmission(APIView):
    permission_classes = (IsAuthenticated,)

    def load(self, request, pk):
        return get_object_or_404(Submission.objects.select_related('journal'), pk=pk, author=request.user)

    def detail(self, sub):
        versions = sub.document_versions.filter(uploaded_by=sub.author, is_review_copy=False).order_by('-version_number')
        return {
            **author_row(sub),
            'cover_letter': clean_html(sub.cover_letter),
            'files': [{'id': v.pk, 'number': v.version_number, 'notes': v.notes, 'uploaded_at': v.uploaded_at,
                       'url': reverse('download_document', args=[v.pk])} for v in versions],
            'reviews': _reviews_for_author(sub),
            'revision': _revision_request(sub),
            'fee': _fee(sub) if sub.active_fee else None,
            'processing_fee': _processing_fee(sub), 'timeline': _timeline(sub),
            'proof': author_proof(sub),
            'can_edit': sub.is_editable_by_author and sub.status != 'revision_requested',
            'article_url': (f'/articles/{sub.published_article_id}/'
                            if sub.status == 'published' and sub.published_article_id else None),
        }

    def get(self, request, pk):
        return Response(self.detail(self.load(request, pk)))

    def patch(self, request, pk):
        sub = self.load(request, pk)
        if not sub.is_editable_by_author:
            raise PermissionDenied('An editor has already decided on this manuscript, so it can’t be edited.')
        changed = []
        if 'title' in request.data:
            t = (request.data.get('title') or '').strip()
            if not t:
                raise ValidationError({'title': 'Give your manuscript a title.'})
            sub.title, _ = t[:300], changed.append('title')
        if 'cover_letter' in request.data:
            sub.cover_letter, _ = clean_html(request.data.get('cover_letter')), changed.append('cover letter')
        doc = request.FILES.get('document')
        _check_file(doc, 'document', WORD, MAX_MANUSCRIPT)
        sub.save()
        if doc:
            v = DocumentVersion.objects.create(submission=sub, uploaded_by=request.user, document=doc,
                                               notes='Author replaced the manuscript')
            sub.document = doc
            sub.save(update_fields=['document'])
            _log(sub, request.user, 'Author replaced the manuscript', {'version': v.version_number})
        elif changed:
            _log(sub, request.user, 'Author edited submission details', {'fields': changed})
        return Response(self.detail(sub))


class AuthorRevise(AuthorSubmission):
    def post(self, request, pk):
        sub = self.load(request, pk)
        if sub.status != 'revision_requested':
            raise ValidationError('This manuscript isn’t waiting for a revision.')
        doc = request.FILES.get('document')
        if not doc:
            raise ValidationError({'document': 'Upload your revised manuscript.'})
        _check_file(doc, 'document', WORD, MAX_MANUSCRIPT)
        notes = (request.data.get('notes') or '').strip()
        v = DocumentVersion.objects.create(submission=sub, uploaded_by=request.user, document=doc,
                                           notes=notes or 'Revised manuscript')
        sub.status, sub.document = 'revised', doc
        sub.save()
        _log(sub, request.user, 'Revised document submitted', {'version': v.version_number})
        emails.send_templated_email('editor_revision_in', emails.journal_editor_emails(sub.journal), {
            **emails.submission_context(sub, request), 'author_notes': notes or '(none)'}, journal=sub.journal)
        return Response(self.detail(sub))


class AuthorProof(AuthorSubmission):
    """``{"decision": "approve" | "changes", "notes": ""}``"""
    def post(self, request, pk):
        sub = self.load(request, pk)
        answer_proof(sub, request)
        return Response(self.detail(self.load(request, pk)))


class AuthorAnnotatedCopy(APIView):
    """A reviewer's annotated file, with the reviewer's name stripped from the Word metadata."""
    permission_classes = (IsAuthenticated,)

    def get(self, request, pk, aid):
        sub = get_object_or_404(Submission, pk=pk, author=request.user)
        if _reviews_for_author(sub) is None:
            raise NotFound()
        a = get_object_or_404(Assignment, pk=aid, submission=sub, status='completed')
        if not a.amended_document:
            raise NotFound()
        return _clean_download(a.amended_document, f'{sub.anonymized_identifier}-reviewer-comments')


def _clean_download(field, stem):
    from ..utils import sanitize_document_metadata
    name = field.name.rsplit('/', 1)[-1]
    ext = name.rsplit('.', 1)[-1].lower() if '.' in name else ''
    data = None
    if ext == 'docx':
        try:
            data = sanitize_document_metadata(field.path)
        except Exception:
            data = None
    if data is not None:
        body, ctype = data.getvalue(), 'application/vnd.openxmlformats-officedocument.wordprocessingml.document'
    else:
        with field.open('rb') as fh:
            body = fh.read()
        ctype = {'pdf': 'application/pdf', 'doc': 'application/msword'}.get(
            ext, 'application/vnd.openxmlformats-officedocument.wordprocessingml.document')
    resp = HttpResponse(body, content_type=ctype)
    resp['Content-Disposition'] = f'attachment; filename="{stem}.{ext or "docx"}"'
    return resp


# ================================================================ reviewers

def _due(a):
    return timezone.localtime(a.assigned_at + timedelta(days=SiteSettings.load().review_days)).date()


def assignment_row(a, guest_token=None):
    sub = a.submission
    return {
        'id': a.pk, 'submission_id': sub.pk, 'manuscript_id': sub.anonymized_identifier, 'title': sub.title,
        'journal': journal_tag(sub.journal), 'status': a.status, 'assigned_at': a.assigned_at,
        'due': _due(a), 'overdue': a.status == 'active' and _due(a) < timezone.localdate(),
        'completed_at': a.completed_at,
        'recommendation': REC_LABEL.get(a.recommendation) if a.recommendation else None,
        'url': (f'/guest-review/{sub.pk}/{a.access_token}/' if guest_token else f'/assignments/{sub.pk}/work/'),
        'unread_messages': sub.messages.filter(
            thread=f'guest-{a.guest_reviewer_id}' if a.guest_reviewer_id else f'user-{a.assigned_to_id}',
            from_editor=True, is_read=False).count(),
    }


def review_detail(a, *, guest=False):
    sub = a.submission
    key = f'guest-{a.guest_reviewer_id}' if guest else f'user-{a.assigned_to_id}'
    copies = sub.document_versions.filter(is_review_copy=True).order_by('-version_number')
    dl = (lambda v: reverse('guest_download_document', args=[v.pk, a.access_token])) if guest else \
        (lambda v: reverse('download_document', args=[v.pk]))
    return {
        **assignment_row(a, guest_token=a.access_token if guest else None),
        'notes': a.notes, 'feedback': clean_html(a.feedback), 'recommendation_key': a.recommendation,
        'annotated_name': a.amended_document.name.rsplit('/', 1)[-1] if a.amended_document else None,
        'files': [{'id': v.pk, 'number': v.version_number, 'uploaded_at': v.uploaded_at, 'url': dl(v)} for v in copies],
        'choices': [{'value': k, 'label': v} for k, v in REC_CHOICES],
        'certificate_url': None if a.status != 'completed' else (
            reverse('guest_certificate', args=[sub.pk, a.access_token]) if guest
            else reverse('review_certificate', args=[a.pk])),
        'messages': messaging.message_rows(sub, key, viewer_is_editor=False),
    }


def submit_review(a, request, *, guest=False):
    if a.status != 'active':
        raise ValidationError('This review has already been submitted.')
    rec = request.data.get('recommendation')
    feedback = clean_html(request.data.get('feedback'))
    errors = {}
    if rec not in REC_LABEL:
        errors['recommendation'] = 'Choose a recommendation.'
    if text_length(feedback) < 50:
        errors['feedback'] = 'Write at least a few sentences (50 characters) for the author and editors.'
    if errors:
        raise ValidationError(errors)
    f = request.FILES.get('annotated')
    _check_file(f, 'annotated', ('doc', 'docx', 'pdf'), MAX_REVIEW_FILE)
    a.recommendation, a.feedback, a.status, a.completed_at = rec, feedback, 'completed', timezone.now()
    if f:
        a.amended_document = f
    a.save()
    sub = a.submission
    who = emails.person(a.guest_reviewer if guest else a.assigned_to)
    _log(sub, None if guest else request.user, f'Reviewer {who} submitted feedback', {'recommendation': rec})
    try:
        emails.send_templated_email('editor_guest_review_in', emails.journal_editor_emails(sub.journal), {
            **emails.submission_context(sub, request), 'reviewer_name': who, 'reviewer_email': a.reviewer_email,
            'recommendation': REC_LABEL[rec],
            'amended_note': 'The reviewer also uploaded an annotated copy of the manuscript.' if f else '',
        }, journal=sub.journal)
        if guest:
            from ..submission_views import send_guest_feedback_confirmation
            send_guest_feedback_confirmation(a, request)
    except Exception:
        logger.error('Review notification failed for submission %s', sub.pk, exc_info=True)
    return review_detail(a, guest=guest)


def post_thread(sub, key, request, *, user=None, guest=None):
    content = (request.data.get('content') or '').strip()
    att = request.FILES.get('attachment')
    if not content and not att:
        raise ValidationError({'content': 'Write a message.'})
    err = messaging.validate_attachment(att)
    if err:
        raise ValidationError({'attachment': err})
    messaging.post(sub, key, content, request, user=user, guest=guest, from_editor=False, attachment=att)
    return messaging.message_rows(sub, key, viewer_is_editor=False)


class MyAssignments(APIView):
    permission_classes = (IsAuthenticated,)

    def get(self, request):
        qs = (Assignment.objects.filter(assigned_to=request.user, role='reviewer', status__in=('active', 'completed'))
              .select_related('submission__journal').order_by('-assigned_at'))
        return Response([assignment_row(a) for a in qs])


class MyReview(APIView):
    permission_classes = (IsAuthenticated,)

    def load(self, request, pk):
        a = (Assignment.objects.filter(submission_id=pk, assigned_to=request.user, role='reviewer',
                                       status__in=('active', 'completed'))
             .select_related('submission__journal').order_by('status', '-assigned_at').first())
        if a is None:
            raise NotFound('You aren’t reviewing this manuscript.')
        return a

    def get(self, request, pk):
        return Response(review_detail(self.load(request, pk)))

    def post(self, request, pk):
        return Response(submit_review(self.load(request, pk), request))


class MyReviewThread(MyReview):
    def post(self, request, pk):
        a = self.load(request, pk)
        return Response(post_thread(a.submission, f'user-{request.user.pk}', request, user=request.user), status=201)


class AuthorThread(APIView):
    permission_classes = (IsAuthenticated,)

    def get(self, request, pk):
        sub = get_object_or_404(Submission, pk=pk, author=request.user)
        return Response(messaging.message_rows(sub, SubmissionMessage.THREAD_AUTHOR, viewer_is_editor=False))

    def post(self, request, pk):
        sub = get_object_or_404(Submission, pk=pk, author=request.user)
        return Response(post_thread(sub, SubmissionMessage.THREAD_AUTHOR, request, user=request.user), status=201)


# ------------------------------------------------------------------- guests

class GuestHome(APIView):
    """A guest reviewer's landing page from their invitation link."""
    permission_classes = (AllowAny,)

    def get(self, request, token):
        g = GuestReviewer.objects.filter(invitation_token=token).first()
        if g is None:
            raise NotFound('This link isn’t valid.')
        if not g.is_token_valid():
            return Response({'expired': True, 'name': g.first_name})
        qs = (Assignment.objects.filter(guest_reviewer=g, status__in=('active', 'completed'))
              .select_related('submission__journal').order_by('-assigned_at'))
        return Response({'expired': False, 'name': g.first_name or emails.person(g),
                         'assignments': [assignment_row(a, guest_token=True) for a in qs]})


@csrf_checked
class GuestReview(APIView):
    permission_classes = (AllowAny,)

    def load(self, pk, access):
        a = (Assignment.objects.filter(submission_id=pk, access_token=access, guest_reviewer__isnull=False)
             .select_related('submission__journal', 'guest_reviewer').first())
        if a is None:
            raise NotFound('This review link isn’t valid.')
        return a

    def get(self, request, pk, access):
        a = self.load(pk, access)
        return Response({**review_detail(a, guest=True),
                         'home_url': f'/guest-review/{a.guest_reviewer.invitation_token}/'})

    def post(self, request, pk, access):
        return Response(submit_review(self.load(pk, access), request, guest=True))


class GuestThread(GuestReview):
    def post(self, request, pk, access):
        a = self.load(pk, access)
        return Response(post_thread(a.submission, f'guest-{a.guest_reviewer_id}', request,
                                    guest=a.guest_reviewer), status=201)


# --------------------------------------------------------- reviewer applying

@csrf_checked
class ReviewerApply(APIView):
    permission_classes = (AllowAny,)

    def get(self, request):
        return Response({
            'open': SiteSettings.load().accept_reviewer_applications,
            'journals': [{'id': j.pk, **journal_tag(j)} for j in Journal.objects.filter(is_active=True).order_by('order', 'name')],
        })

    def post(self, request):
        from ..forms import ReviewerApplicationForm
        from ..reviewer_views import _applicant, _notify_editors_of_application
        if not SiteSettings.load().accept_reviewer_applications:
            raise PermissionDenied('We aren’t taking reviewer applications at the moment.')
        last = request.session.get('reviewer_apply_ts')
        now = timezone.now().timestamp()
        if last and now - last < 120:
            raise ValidationError({'detail': 'Please wait a couple of minutes before applying again.'})
        data = request.data.copy() if hasattr(request.data, 'copy') else dict(request.data)
        _check_file(request.FILES.get('cv'), 'cv', ('pdf', 'doc', 'docx'), MAX_MANUSCRIPT)
        form = ReviewerApplicationForm(data, request.FILES)
        if not form.is_valid():
            raise ValidationError(_errors(form))
        app = form.save()
        request.session['reviewer_apply_ts'] = now
        try:
            emails.send_templated_email('reviewer_application_received', [app.email], _applicant(app))
            _notify_editors_of_application(app, request)
        except Exception:
            logger.error('Reviewer application emails failed', exc_info=True)
        return Response({'detail': 'received'}, status=201)

