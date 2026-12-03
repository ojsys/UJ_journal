"""Reviewer pool and reviewer applications.

The pool has two kinds of member, shown as one list:

* ``user``  — an account with the per-journal Reviewer role (or the legacy
  ``Profile.is_reviewer`` flag). Details live on ``Profile``.
* ``guest`` — a token-based :class:`GuestReviewer` with no login.

Rows are keyed ``"user-<id>"`` / ``"guest-<id>"`` so the client can address
either kind through the same endpoints.
"""
from django.contrib.auth import get_user_model
from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from ..models import Assignment, GuestReviewer, Journal, JournalRole, Profile, ReviewerApplication
from ..permissions import WORKFLOW_ROLES, is_site_admin, journals_for
from .permissions import IsJournalStaff

User = get_user_model()

def max_active_reviews():
    """Active reviews one reviewer may hold at once (Site settings)."""
    from ..models import SiteSettings
    return SiteSettings.objects.values_list('max_active_reviews', flat=True).first() or 3


class _WorkflowView(APIView):
    """Base for views limited to editors who run peer review."""
    permission_classes = (IsAuthenticated, IsJournalStaff)
    journal_roles = WORKFLOW_ROLES


def _tags(text):
    return [t.strip() for t in (text or '').replace(';', ',').split(',') if t.strip()]


def _stats(assignments):
    active = sum(1 for a in assignments if a.status == 'active')
    done = [a for a in assignments if a.status == 'completed']
    turn = [(a.completed_at - a.assigned_at).total_seconds() / 86400 for a in done if a.completed_at]
    return active, len(done), (round(sum(turn) / len(turn)) if turn else None)


def _status(active, on_leave_until, is_active, cap):
    today = timezone.localdate()
    if not is_active:
        return 'inactive', 'Inactive'
    if on_leave_until and on_leave_until >= today:
        return 'leave', f"On leave until {on_leave_until.day} {on_leave_until:%b %Y}"
    if active >= cap:
        return 'full', 'At capacity'
    return 'ok', 'Available'


def _recent(assignments):
    out = []
    for a in sorted(assignments, key=lambda x: x.assigned_at, reverse=True)[:5]:
        out.append({
            'submission_id': a.submission_id,
            'manuscript': a.submission.anonymized_identifier,
            'journal': a.submission.journal.short_name,
            'status': a.get_status_display(),
            'recommendation': a.get_recommendation_display() if a.recommendation else '',
            'assigned_at': a.assigned_at, 'completed_at': a.completed_at,
        })
    return out


def _user_row(user, assignments, detail=False, cap=None):
    cap = cap or max_active_reviews()
    p = getattr(user, 'profile', None)
    roles = [r for r in user.journal_roles.all() if r.role == JournalRole.ROLE_REVIEWER]
    active, done, turnaround = _stats(assignments)
    key, label = _status(active, p.on_leave_until if p else None, user.is_active, cap)
    row = {
        'key': f'user-{user.pk}', 'kind': 'user', 'id': user.pk,
        'name': user.get_full_name() or user.email, 'email': user.email,
        'first_name': user.first_name, 'last_name': user.last_name,
        'affiliation': p.affiliation if p else '', 'expertise': _tags(p.expertise_areas if p else ''),
        'journals': [{'id': r.journal_id, 'short_name': r.journal.short_name, 'color': r.journal.color} for r in roles],
        'on_leave_until': p.on_leave_until if p else None, 'is_active': user.is_active,
        'active': active, 'max_active': cap, 'completed': done, 'turnaround_days': turnaround,
        'status': key, 'status_label': label,
    }
    if detail:
        row['recent'] = _recent(assignments)
    return row


def _guest_row(guest, assignments, detail=False, cap=None):
    cap = cap or max_active_reviews()
    active, done, turnaround = _stats(assignments)
    key, label = _status(active, guest.on_leave_until, guest.is_active, cap)
    row = {
        'key': f'guest-{guest.pk}', 'kind': 'guest', 'id': guest.pk,
        'name': guest.get_full_name() or guest.email, 'email': guest.email,
        'first_name': guest.first_name, 'last_name': guest.last_name,
        'affiliation': guest.affiliation, 'expertise': _tags(guest.expertise_areas),
        'journals': [{'id': j.pk, 'short_name': j.short_name, 'color': j.color} for j in guest.journals.all()],
        'on_leave_until': guest.on_leave_until, 'is_active': guest.is_active,
        'active': active, 'max_active': cap, 'completed': done, 'turnaround_days': turnaround,
        'status': key, 'status_label': label,
    }
    if detail:
        row['recent'] = _recent(assignments)
    return row


def _assignments_by(field, ids):
    out = {}
    qs = (Assignment.objects.filter(role='reviewer', **{f'{field}__in': ids})
          .select_related('submission__journal'))
    for a in qs:
        out.setdefault(getattr(a, f'{field}_id'), []).append(a)
    return out


def _pool_users():
    return (User.objects.filter(Q(journal_roles__role=JournalRole.ROLE_REVIEWER) | Q(profile__is_reviewer=True))
            .distinct().select_related('profile').prefetch_related('journal_roles__journal'))


class ReviewerPool(_WorkflowView):
    """GET the whole pool (filterable); POST to add a reviewer."""

    def get(self, request):
        users = list(_pool_users())
        guests = list(GuestReviewer.objects.prefetch_related('journals'))
        ua = _assignments_by('assigned_to', [u.pk for u in users])
        ga = _assignments_by('guest_reviewer', [g.pk for g in guests])
        cap = max_active_reviews()
        rows = [_user_row(u, ua.get(u.pk, []), cap=cap) for u in users]
        rows += [_guest_row(g, ga.get(g.pk, []), cap=cap) for g in guests]

        all_tags = sorted({t for r in rows for t in r['expertise']}, key=str.lower)

        q = request.query_params.get('q', '').strip().lower()
        if q:
            rows = [r for r in rows if q in ' '.join(
                [r['name'], r['email'], r['affiliation'], *r['expertise']]).lower()]
        tag = request.query_params.get('expertise')
        if tag:
            rows = [r for r in rows if tag.lower() in (t.lower() for t in r['expertise'])]
        avail = request.query_params.get('availability')
        if avail:
            rows = [r for r in rows if r['status'] == avail]
        journal = request.query_params.get('journal')
        if journal:
            rows = [r for r in rows if any(str(j['id']) == journal for j in r['journals'])]
        rows.sort(key=lambda r: r['name'].lower())
        return Response({'reviewers': rows, 'expertise': all_tags, 'max_active': cap})

    def post(self, request):
        """Add a reviewer: an existing account (``user``) or a guest by email."""
        ser = AddReviewerSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        d = ser.validated_data
        journals = _allowed_journals(request.user, d.get('journals', []))
        with transaction.atomic():
            if d.get('user'):
                user = d['user']
                profile, _ = Profile.objects.get_or_create(user=user)
                profile.is_reviewer = True
                if d.get('affiliation'):
                    profile.affiliation = d['affiliation']
                if d.get('expertise'):
                    profile.expertise_areas = d['expertise']
                profile.save()
                for j in journals:
                    JournalRole.objects.get_or_create(user=user, journal=j, role=JournalRole.ROLE_REVIEWER,
                                                      defaults={'granted_by': request.user})
                row = _user_row(User.objects.prefetch_related('journal_roles__journal').get(pk=user.pk), [])
            else:
                email = d['email'].lower()
                if GuestReviewer.objects.filter(email__iexact=email).exists():
                    raise ValidationError({'email': 'A guest reviewer with this email already exists.'})
                if User.objects.filter(email__iexact=email).exists():
                    raise ValidationError({'email': 'This person has an account. Add them as an existing account instead.'})
                guest = GuestReviewer.objects.create(
                    email=email, first_name=d['first_name'], last_name=d.get('last_name', ''),
                    affiliation=d.get('affiliation', ''), expertise_areas=d.get('expertise', ''),
                    created_by=request.user,
                )
                guest.journals.set(journals)
                row = _guest_row(guest, [])
        if not d.get('user'):
            from ..submission_views import send_guest_invitation_email
            try:
                send_guest_invitation_email(guest, request)
            except Exception:  # an email outage shouldn't lose the record
                row['invite_failed'] = True
        return Response(row, status=201)


class AddReviewerSerializer(serializers.Serializer):
    user = serializers.PrimaryKeyRelatedField(queryset=User.objects.all(), required=False, allow_null=True)
    email = serializers.EmailField(required=False, allow_blank=True)
    first_name = serializers.CharField(max_length=100, required=False, allow_blank=True)
    last_name = serializers.CharField(max_length=100, required=False, allow_blank=True)
    affiliation = serializers.CharField(max_length=300, required=False, allow_blank=True)
    expertise = serializers.CharField(required=False, allow_blank=True)
    journals = serializers.PrimaryKeyRelatedField(queryset=Journal.objects.all(), many=True, required=False)

    def validate(self, attrs):
        if not attrs.get('user'):
            if not attrs.get('email'):
                raise ValidationError({'email': 'Enter an email address, or pick an existing account.'})
            if not attrs.get('first_name'):
                raise ValidationError({'first_name': 'Enter the reviewer’s first name.'})
        return attrs


def _allowed_journals(user, journals):
    """Editors may only assign reviewers to journals they run review for."""
    allowed = set(journals_for(user, roles=WORKFLOW_ROLES).values_list('pk', flat=True))
    bad = [j for j in journals if j.pk not in allowed]
    if bad:
        raise PermissionDenied(f"You can't add reviewers to {', '.join(j.short_name for j in bad)}.")
    return journals


class UpdateReviewerSerializer(serializers.Serializer):
    first_name = serializers.CharField(max_length=100, required=False)
    last_name = serializers.CharField(max_length=100, required=False, allow_blank=True)
    affiliation = serializers.CharField(max_length=300, required=False, allow_blank=True)
    expertise = serializers.ListField(child=serializers.CharField(max_length=60), required=False)
    journals = serializers.PrimaryKeyRelatedField(queryset=Journal.objects.all(), many=True, required=False)
    on_leave_until = serializers.DateField(required=False, allow_null=True)
    is_active = serializers.BooleanField(required=False)


class ReviewerDetail(_WorkflowView):

    def _load(self, kind, pk):
        if kind == 'user':
            user = get_object_or_404(_pool_users(), pk=pk)
            return user, _assignments_by('assigned_to', [pk]).get(pk, [])
        if kind == 'guest':
            guest = get_object_or_404(GuestReviewer.objects.prefetch_related('journals'), pk=pk)
            return guest, _assignments_by('guest_reviewer', [pk]).get(pk, [])
        raise ValidationError('Unknown reviewer kind.')

    def _row(self, kind, obj, assignments):
        return (_user_row if kind == 'user' else _guest_row)(obj, assignments, detail=True)

    def get(self, request, kind, pk):
        obj, assignments = self._load(kind, pk)
        return Response(self._row(kind, obj, assignments))

    def patch(self, request, kind, pk):
        obj, assignments = self._load(kind, pk)
        ser = UpdateReviewerSerializer(data=request.data, partial=True)
        ser.is_valid(raise_exception=True)
        d = ser.validated_data
        mine = set(journals_for(request.user, roles=WORKFLOW_ROLES).values_list('pk', flat=True))

        with transaction.atomic():
            if kind == 'user':
                profile, _ = Profile.objects.get_or_create(user=obj)
                for f in ('affiliation', 'on_leave_until'):
                    if f in d:
                        setattr(profile, f, d[f])
                if 'expertise' in d:
                    profile.expertise_areas = ', '.join(d['expertise'])
                profile.save()
                # Names and account status belong to Users & roles, not here.
                if 'journals' in d:
                    wanted = {j.pk for j in d['journals']}
                    current = set(obj.journal_roles.filter(role=JournalRole.ROLE_REVIEWER)
                                  .values_list('journal_id', flat=True))
                    for jid in (wanted - current) & mine:
                        JournalRole.objects.create(user=obj, journal_id=jid, role=JournalRole.ROLE_REVIEWER,
                                                   granted_by=request.user)
                    obj.journal_roles.filter(role=JournalRole.ROLE_REVIEWER,
                                             journal_id__in=(current - wanted) & mine).delete()
                obj = User.objects.select_related('profile').prefetch_related('journal_roles__journal').get(pk=obj.pk)
            else:
                for f in ('first_name', 'last_name', 'affiliation', 'on_leave_until', 'is_active'):
                    if f in d:
                        setattr(obj, f, d[f])
                if 'expertise' in d:
                    obj.expertise_areas = ', '.join(d['expertise'])
                obj.save()
                if 'journals' in d:
                    # Only touch journals this editor runs; keep the rest as they were.
                    keep = [j for j in obj.journals.all() if j.pk not in mine]
                    obj.journals.set(keep + [j for j in d['journals'] if j.pk in mine])
                obj = GuestReviewer.objects.prefetch_related('journals').get(pk=obj.pk)
        return Response(self._row(kind, obj, assignments))


class ReviewerResendInvite(_WorkflowView):

    def post(self, request, pk):
        guest = get_object_or_404(GuestReviewer, pk=pk)
        guest.regenerate_token()
        from ..submission_views import send_guest_invitation_email
        send_guest_invitation_email(guest, request)
        return Response({'sent': True})


# ---------------------------------------------------------------- applications

def _application_row(a):
    return {
        'id': a.pk, 'name': a.get_full_name(), 'email': a.email,
        'position': a.position, 'affiliation': a.affiliation,
        'qualifications': a.qualifications, 'expertise': _tags(a.expertise_areas),
        'statement': a.statement,
        'journals': [{'id': j.pk, 'short_name': j.short_name, 'color': j.color} for j in a.journals_of_interest.all()],
        'cv_url': a.cv.url if a.cv else None,
        'status': a.status, 'status_label': a.get_status_display(),
        'created_at': a.created_at, 'review_notes': a.review_notes,
        'reviewed_by': (a.reviewed_by.get_full_name() or a.reviewed_by.email) if a.reviewed_by_id else None,
        'reviewed_at': a.reviewed_at,
        'existing_account': User.objects.filter(email__iexact=a.email).exists(),
    }


class ApplicationList(_WorkflowView):

    def get(self, request):
        status = request.query_params.get('status', 'pending')
        qs = (ReviewerApplication.objects.select_related('reviewed_by')
              .prefetch_related('journals_of_interest').order_by('-created_at'))
        if status != 'all':
            qs = qs.filter(status=status)
        if not is_site_admin(request.user):
            # Editors see applications for their journals, plus ones naming none.
            mine = journals_for(request.user, roles=WORKFLOW_ROLES)
            qs = qs.filter(Q(journals_of_interest__in=mine) | Q(journals_of_interest__isnull=True)).distinct()
        return Response([_application_row(a) for a in qs])


class ApplicationDecide(_WorkflowView):
    """``{"decision": "approve_user" | "approve_guest" | "reject" | "more_info", "notes": "..."}``"""

    def post(self, request, pk):
        from ..reviewer_views import decide_application
        application = get_object_or_404(ReviewerApplication, pk=pk)
        if application.status != 'pending':
            raise ValidationError('This application has already been decided.')
        decision = request.data.get('decision')
        notes = (request.data.get('notes') or '').strip()

        if decision == 'more_info':
            if not notes:
                raise ValidationError({'notes': 'Write what you need from the applicant.'})
            _ask_for_more_info(application, request, notes)
            message = f'Asked {application.get_full_name()} for more information.'
        elif decision in ('approve_user', 'approve_guest', 'reject'):
            message = decide_application(application, request, decision, notes)
        else:
            raise ValidationError({'decision': 'Choose approve_user, approve_guest, reject or more_info.'})
        application.refresh_from_db()
        return Response({'message': message, 'application': _application_row(application)})


def _ask_for_more_info(application, request, notes):
    stamp = timezone.localtime().strftime('%d %b %Y')
    who = request.user.get_full_name() or request.user.email
    application.review_notes = (
        f"{application.review_notes}\n\n" if application.review_notes else ''
    ) + f"[{stamp}] More information requested by {who}:\n{notes}"
    application.save(update_fields=['review_notes', 'updated_at'])
    from .. import emails
    emails.send_templated_email('reviewer_application_more_info', [application.email], {
        'applicant_name': application.get_full_name() or application.email, 'editor_note': notes,
    }, fail_silently=False)
