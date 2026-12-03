"""
Volunteer peer-reviewer portal.

Public side: anyone can apply to review, no account needed.
Editorial side: staff review applications and, on approval, turn an applicant
into either a login account or a token-based guest reviewer — reusing the
existing guest-invite machinery.
"""
import logging

from django.contrib.auth.tokens import default_token_generator
from django.urls import reverse
from django.utils import timezone
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode

from .models import CustomUser, GuestReviewer, JournalRole, Profile
from .permissions import WORKFLOW_ROLES
from . import emails

logger = logging.getLogger('journalapp')


# ---------------------------------------------------------------------------
# Email helpers
# ---------------------------------------------------------------------------

def _applicant(application):
    return {'applicant_name': application.get_full_name() or application.email}


def _notify_editors_of_application(application, request):
    """Tell editorial staff a new application arrived."""
    recipients = set(
        CustomUser.objects.filter(is_staff=True, is_active=True)
        .values_list('email', flat=True)
    )
    recipients.update(
        CustomUser.objects.filter(
            is_active=True,
            journal_roles__role__in=WORKFLOW_ROLES,
        ).values_list('email', flat=True)
    )
    emails.send_templated_email('editor_new_reviewer_application', list(recipients), {
        **_applicant(application),
        'applicant_email': application.email,
        'affiliation': application.affiliation or '—',
        'expertise': application.expertise_areas or '—',
        'admin_url': request.build_absolute_uri('/console/reviewers?tab=apps'),
    }, fail_silently=False)


# ---------------------------------------------------------------------------
# Public application
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# Editorial management
# ---------------------------------------------------------------------------


def decide_application(application, request, decision, notes=''):
    """Apply an editor's decision and notify the applicant.

    Shared by the Django page and the console API. Returns a one-line summary
    for the person who decided.
    """
    if decision == 'reject':
        return _reject(application, request, notes)
    if decision == 'approve_user':
        return _approve_as_user(application, request, notes)
    if decision == 'approve_guest':
        return _approve_as_guest(application, request, notes)
    raise ValueError(f'Unknown decision {decision!r}')


def _finalise(application, request, notes, status):
    application.status = status
    application.review_notes = notes
    application.reviewed_by = request.user
    application.reviewed_at = timezone.now()
    application.save()


def _reject(application, request, notes):
    _finalise(application, request, notes, 'rejected')
    try:
        emails.send_templated_email('reviewer_application_declined', [application.email], {
            **_applicant(application), 'editor_note': emails.note(notes),
        }, fail_silently=False)
    except Exception:
        logger.error('Reviewer rejection email failed', exc_info=True)
    return 'Application declined and the applicant notified.'


def _approve_as_user(application, request, notes):
    """Turn the applicant into a login account with reviewer rights."""
    existing = CustomUser.objects.filter(email__iexact=application.email).first()

    if existing:
        user = existing
        profile, _ = Profile.objects.get_or_create(user=user)
        profile.is_reviewer = True
        profile.save(update_fields=['is_reviewer'])
        set_password_url = None
    else:
        user = CustomUser.objects.create(
            email=application.email.lower(),
            first_name=application.first_name,
            last_name=application.last_name,
            is_active=True,
        )
        user.set_unusable_password()
        user.save()
        # Profile is created by a post_save signal; ensure the flag is set.
        profile, _ = Profile.objects.get_or_create(user=user)
        profile.is_reviewer = True
        profile.save(update_fields=['is_reviewer'])
        # A set-password link using the standard token flow (reuses the existing
        # password_reset_confirm page — no reliance on a reset-email template).
        uid = urlsafe_base64_encode(force_bytes(user.pk))
        token = default_token_generator.make_token(user)
        set_password_url = request.build_absolute_uri(
            reverse('password_reset_confirm', kwargs={'uidb64': uid, 'token': token})
        )

    profile.affiliation = profile.affiliation or application.affiliation
    profile.expertise_areas = profile.expertise_areas or application.expertise_areas
    profile.save(update_fields=['affiliation', 'expertise_areas'])
    for journal in application.journals_of_interest.all():
        JournalRole.objects.get_or_create(
            user=user, journal=journal, role=JournalRole.ROLE_REVIEWER,
            defaults={'granted_by': request.user},
        )

    application.created_user = user
    _finalise(application, request, notes, 'approved')

    try:
        access = (f"Set your password to sign in:\n{set_password_url}" if set_password_url else
                  f"Sign in with your existing account:\n{request.build_absolute_uri(reverse('login'))}")
        emails.send_templated_email('reviewer_application_approved', [application.email], {
            **_applicant(application), 'access_instructions': access, 'editor_note': emails.note(notes),
        }, fail_silently=False)
    except Exception:
        logger.error('Reviewer approval (user) email failed', exc_info=True)

    return f'{application.get_full_name()} approved as a reviewer with a login account.'


def _approve_as_guest(application, request, notes):
    """Turn the applicant into a token-based guest reviewer."""
    guest = GuestReviewer.objects.filter(email__iexact=application.email).first()
    if not guest:
        guest = GuestReviewer.objects.create(
            email=application.email.lower(),
            first_name=application.first_name,
            last_name=application.last_name,
            affiliation=application.affiliation,
            expertise_areas=application.expertise_areas,
            created_by=request.user,
        )

    guest.journals.add(*application.journals_of_interest.all())

    application.guest_reviewer = guest
    _finalise(application, request, notes, 'approved')

    # Reuse the existing guest-invite email.
    from .submission_views import send_guest_invitation_email
    try:
        send_guest_invitation_email(guest, request)
    except Exception:
        logger.error('Reviewer approval (guest) invitation failed', exc_info=True)

    return (f'{application.get_full_name()} approved and added as a guest reviewer; '
            f'an invitation was sent.')
