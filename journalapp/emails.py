"""Every automatic email the system sends, editable from the admin console.

Each email has a key in :data:`REGISTRY` with its default subject and body.
Admins can edit any of them (for all journals, or per journal) on the Email
templates screen; edits are stored as :class:`~journalapp.models.EmailTemplate`.

Bodies are plain text with ``{placeholders}``. :func:`send_templated_email`
fills them, then sends a plain-text part plus a simple branded HTML part.
Placeholders that stand for optional content (an editor's note, reviewer
comments) are passed in already worded, or as ``''`` when absent, and blank
lines left behind are tidied away.
"""
import html
import logging
import re
from dataclasses import dataclass, field

from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string

from .utils import get_from_email

logger = logging.getLogger('journalapp')

AUTHORS, REVIEWERS, EDITORS, ACCOUNTS = 'Authors', 'Reviewers', 'Editors', 'Accounts'
GROUPS = (AUTHORS, REVIEWERS, EDITORS, ACCOUNTS)

#: Placeholders available in every email.
COMMON = ('site_name', 'journal_name', 'journal_abbr', 'contact_email', 'editor_signature')


@dataclass(frozen=True)
class EmailDef:
    key: str
    name: str
    group: str
    to: str                      # who receives it, for the admin screen
    when: str                    # when it is sent
    subject: str
    body: str
    placeholders: tuple = ()
    sample: dict = field(default_factory=dict)


def _d(*args, **kw):
    e = EmailDef(*args, **kw)
    return e.key, e


SIGN = '{editor_signature}'

REGISTRY = dict([
    # ------------------------------------------------------------- authors
    _d('submission_received', 'Submission received', AUTHORS, 'the author', 'right after they submit',
       '[{journal_abbr}] We received your manuscript {manuscript_id}',
       'Dear {author_name},\n\nThank you for submitting "{manuscript_title}" to {journal_name}. '
       'Your manuscript ID is {manuscript_id}.\n\nYou can follow its progress at:\n{submission_url}\n\n' + SIGN,
       ('author_name', 'manuscript_title', 'manuscript_id', 'submission_url')),
    _d('revision_requested', 'Revision requested', AUTHORS, 'the author', 'when an editor requests revisions',
       '[{journal_abbr}] Revisions requested for {manuscript_id}',
       'Dear {author_name},\n\nThe editors of {journal_name} have reviewed "{manuscript_title}" '
       '({manuscript_id}) and ask you to revise it before a final decision.\n\n{editor_note}\n\n'
       'Please upload your revised manuscript by {revision_due}:\n{submission_url}\n\n' + SIGN,
       ('author_name', 'manuscript_title', 'manuscript_id', 'editor_note', 'revision_due', 'submission_url')),
    _d('reviews_shared', 'Reviewer feedback shared', AUTHORS, 'the author', 'when an editor shares the reviews',
       '[{journal_abbr}] Review feedback for {manuscript_id}',
       'Dear {author_name},\n\nThe review of "{manuscript_title}" is complete. A summary of the '
       'reviewers\' feedback is below.\n\n{reviews}\n\nPlease read it carefully. If revisions are '
       'needed, upload your revised document from your submission page:\n{submission_url}\n\n' + SIGN,
       ('author_name', 'manuscript_title', 'manuscript_id', 'reviews', 'submission_url')),
    _d('decision_accepted', 'Decision: accepted', AUTHORS, 'the author', 'when an editor approves a submission',
       '[{journal_abbr}] Your manuscript {manuscript_id} has been accepted',
       'Dear {author_name},\n\nCongratulations! "{manuscript_title}" has been accepted for publication '
       'in {journal_name}.\n\nOur editorial team will now prepare the final version. You will hear from '
       'us again when your article is published.\n\n' + SIGN,
       ('author_name', 'manuscript_title', 'manuscript_id')),
    _d('decision_rejected', 'Decision: not accepted', AUTHORS, 'the author', 'when an editor rejects a submission',
       '[{journal_abbr}] Decision on {manuscript_id}',
       'Dear {author_name},\n\nThank you for submitting "{manuscript_title}" to {journal_name}. After '
       'careful consideration, the editors have decided not to proceed with it for publication.\n\n'
       '{editor_note}\n\nWe appreciate the work that went into your manuscript and hope you will '
       'consider submitting future work to us.\n\n' + SIGN,
       ('author_name', 'manuscript_title', 'manuscript_id', 'editor_note')),
    _d('submission_fee_request', 'Processing fee due', AUTHORS, 'the author',
       'right after they submit, if the journal charges a processing fee',
       '[{journal_abbr}] Processing fee for {manuscript_id}',
       'Dear {author_name},\n\nWe have your manuscript "{manuscript_title}" ({manuscript_id}). {journal_name} '
       'charges a processing fee of {amount}, and the editors will start on it once this is paid.\n\nPay securely '
       'online here:\n{payment_url}\n\nIf you believe a fee waiver applies, please contact {contact_email}.\n\n' + SIGN,
       ('author_name', 'manuscript_title', 'manuscript_id', 'amount', 'payment_url')),
    _d('payment_request', 'Publication fee due', AUTHORS, 'the author', 'when an accepted article needs its fee paid',
       '[{journal_abbr}] Publication fee for {manuscript_id}',
       'Dear {author_name},\n\nCongratulations — "{manuscript_title}" has been accepted for publication '
       'in {journal_name}. A publication fee of {amount} is due before it goes live.\n\nPay securely '
       'online here:\n{payment_url}\n\nOnce payment is confirmed we will publish your article. If you '
       'believe a fee waiver applies, please contact {contact_email}.\n\n' + SIGN,
       ('author_name', 'manuscript_title', 'manuscript_id', 'amount', 'payment_url')),
    _d('proof_ready', 'Proof ready to check', AUTHORS, 'the author', 'when an editor sends them the typeset proof',
       '[{journal_abbr}] Please check the proof of {manuscript_id}',
       'Dear {author_name},\n\nThe typeset version of "{manuscript_title}" is ready. Please read it carefully, '
       'then approve it or tell us what to correct:\n{submission_url}\n\n{editor_note}\n\nThis is the version '
       'readers will see, so check names, affiliations, tables and references.\n\n' + SIGN,
       ('author_name', 'manuscript_title', 'manuscript_id', 'submission_url', 'editor_note')),
    _d('article_published', 'Article published', AUTHORS, 'the author', 'when their article goes live',
       '[{journal_abbr}] Your article is now published',
       'Dear {author_name},\n\n"{article_title}" is now published in {journal_name}{issue_label}:\n'
       '{article_url}\n\nThank you for publishing with us.\n\n' + SIGN,
       ('author_name', 'article_title', 'issue_label', 'article_url')),
    _d('legacy_revision', 'Revised document available', AUTHORS, 'the author',
       'when an editor uploads a marked-up document (older article workflow)',
       'Revision required: {article_title}',
       'Dear {author_name},\n\nYour article "{article_title}" needs revision before it can continue '
       'through publication.\n\n{editor_note}\n\nSign in to your dashboard to download the document '
       'with comments:\n{dashboard_url}\n\n' + SIGN,
       ('author_name', 'article_title', 'editor_note', 'dashboard_url')),

    # ----------------------------------------------------------- reviewers
    _d('guest_invitation', 'Guest reviewer invitation', REVIEWERS, 'a guest reviewer',
       'when a guest reviewer is added or their link is re-sent',
       'Invitation to review for {site_name}',
       'Dear {reviewer_name},\n\nYou have been invited to review for {site_name}. We value your '
       'expertise and would appreciate your help in keeping our publications to a high standard.\n\n'
       'Your private reviewer link:\n{review_url}\n\nThe link is unique to you and expires on '
       '{expires_on}. If you have questions, contact {contact_email}.\n\nThank you for your time.\n\n' + SIGN,
       ('reviewer_name', 'review_url', 'expires_on')),
    _d('guest_assignment', 'New review assignment', REVIEWERS, 'a guest reviewer',
       'when a manuscript is assigned to a guest reviewer',
       '[{journal_abbr}] New review assignment: {manuscript_id}',
       'Dear {reviewer_name},\n\nYou have been asked to review manuscript {manuscript_id}, '
       '"{manuscript_title}", for {journal_name}.\n\n{deadline}\n\n{editor_note}\n\nStart your review here:\n'
       '{review_url}\n\nIf you cannot complete this review, please let us know at {contact_email}.\n\n' + SIGN,
       ('reviewer_name', 'manuscript_id', 'manuscript_title', 'deadline', 'editor_note', 'review_url')),
    _d('guest_review_thanks', 'Thank you for reviewing', REVIEWERS, 'a guest reviewer',
       'after they submit a review',
       '[{journal_abbr}] Thank you for your review of {manuscript_id}',
       'Dear {reviewer_name},\n\nThank you — your review of {manuscript_id} has been received '
       '(recommendation: {recommendation}).\n\nThe editors will consider it with the other reviews '
       'before a decision is sent to the author. Your identity stays confidential.\n\nIf you need to '
       'change anything, contact {contact_email} quoting {manuscript_id}.\n\n' + SIGN,
       ('reviewer_name', 'manuscript_id', 'recommendation')),
    _d('review_assignment', 'Review request (account holders)', REVIEWERS, 'a reviewer with an account',
       'when a manuscript is assigned to them',
       '[{journal_abbr}] Review request: {manuscript_id}',
       'Dear {reviewer_name},\n\nYou have been asked to review manuscript {manuscript_id}, '
       '"{manuscript_title}", for {journal_name}.\n\n{deadline}\n\n{editor_note}\n\nSign in to start your review:\n'
       '{review_url}\n\nIf you cannot complete this review, please let us know at {contact_email}.\n\n' + SIGN,
       ('reviewer_name', 'manuscript_id', 'manuscript_title', 'deadline', 'editor_note', 'review_url')),
    _d('review_reminder', 'Review reminder', REVIEWERS, 'a reviewer', 'when an editor sends a reminder',
       '[{journal_abbr}] Reminder: your review of {manuscript_id}',
       'Dear {reviewer_name},\n\nThis is a friendly reminder about your review of {manuscript_id}, '
       '"{manuscript_title}", for {journal_name}. It was requested on {assigned_on}.\n\n{deadline}\n\n'
       'Continue your review here:\n{review_url}\n\nIf you can no longer review it, please tell us at '
       '{contact_email} so we can invite someone else.\n\n' + SIGN,
       ('reviewer_name', 'manuscript_id', 'manuscript_title', 'assigned_on', 'deadline', 'review_url')),
    _d('reviewer_application_received', 'Reviewer application received', REVIEWERS, 'the applicant',
       'right after they apply to become a reviewer',
       'We received your reviewer application',
       'Dear {applicant_name},\n\nThank you for applying to become a peer reviewer with {site_name}. '
       'Our editors will look at your application and reply by email. There is nothing more you need '
       'to do for now.\n\n' + SIGN,
       ('applicant_name',)),
    _d('reviewer_application_approved', 'Reviewer application approved', REVIEWERS, 'the applicant',
       'when an editor approves them as a reviewer',
       'You are now a reviewer for {site_name}',
       'Dear {applicant_name},\n\nYour application to review for {site_name} has been approved.\n\n'
       '{access_instructions}\n\n{editor_note}\n\nThank you for supporting scholarship at the '
       'University of Jos.\n\n' + SIGN,
       ('applicant_name', 'access_instructions', 'editor_note')),
    _d('reviewer_application_declined', 'Reviewer application declined', REVIEWERS, 'the applicant',
       'when an editor declines the application',
       'Update on your reviewer application',
       'Dear {applicant_name},\n\nThank you for your interest in reviewing for {site_name}. After '
       'careful consideration, we are unable to add you to our reviewer panel at this time.\n\n'
       '{editor_note}\n\nWe are grateful for your willingness to help and encourage you to apply '
       'again in future.\n\n' + SIGN,
       ('applicant_name', 'editor_note')),
    _d('reviewer_application_more_info', 'Reviewer application: more information', REVIEWERS,
       'the applicant', 'when an editor asks for more information',
       'About your reviewer application',
       'Dear {applicant_name},\n\nThank you for applying to review for {site_name}. Before we decide, '
       'we would like a little more information:\n\n{editor_note}\n\nPlease reply to this email with '
       'the details.\n\n' + SIGN,
       ('applicant_name', 'editor_note')),

    _d('message_to_party', 'New message from the editors', AUTHORS, 'the author or a reviewer',
       'when an editor sends them a message about a manuscript',
       '[{journal_abbr}] New message about {manuscript_id}',
       'Dear {recipient_name},\n\nThe editorial office of {journal_name} sent you a message about '
       '{manuscript_id}:\n\n{message}\n\nRead and reply here:\n{thread_url}\n\n' + SIGN,
       ('recipient_name', 'manuscript_id', 'message', 'thread_url')),

    # -------------------------------------------------------------- editors
    _d('editor_new_submission', 'New submission alert', EDITORS, 'the journal’s editors',
       'when a submission arrives',
       '[{journal_abbr}] New submission {manuscript_id}',
       'A new manuscript was submitted to {journal_name}.\n\nID: {manuscript_id}\nTitle: '
       '{manuscript_title}\n\nOpen it here:\n{admin_url}',
       ('manuscript_id', 'manuscript_title', 'admin_url')),
    _d('editor_guest_review_in', 'Review received', EDITORS, 'the journal’s editors',
       'when a reviewer submits a review',
       '[{journal_abbr}] Review received for {manuscript_id}',
       '{reviewer_name} ({reviewer_email}) submitted a review of {manuscript_id}, "{manuscript_title}".\n\n'
       'Recommendation: {recommendation}\n{amended_note}\n\nRead the full review:\n{admin_url}',
       ('reviewer_name', 'reviewer_email', 'manuscript_id', 'manuscript_title', 'recommendation',
        'amended_note', 'admin_url')),
    _d('editor_revision_in', 'Revised manuscript received', EDITORS, 'the journal’s editors',
       'when an author uploads a revised manuscript',
       '[{journal_abbr}] Revised manuscript for {manuscript_id}',
       '{author_name} uploaded a revised version of {manuscript_id}, "{manuscript_title}".\n\n'
       'Their note:\n{author_notes}\n\nOpen the manuscript:\n{admin_url}',
       ('author_name', 'manuscript_id', 'manuscript_title', 'author_notes', 'admin_url')),
    _d('editor_proof_response', 'Author answered a proof', EDITORS, 'the journal’s production editors',
       'when an author approves a proof or asks for corrections',
       '[{journal_abbr}] {manuscript_id}: {proof_outcome}',
       '{author_name} has checked the proof of {manuscript_id}, "{manuscript_title}".\n\nOutcome: '
       '{proof_outcome}\n\nTheir note:\n{author_notes}\n\nOpen the manuscript:\n{admin_url}',
       ('author_name', 'manuscript_id', 'manuscript_title', 'proof_outcome', 'author_notes', 'admin_url')),
    _d('editor_new_message', 'New message for the editors', EDITORS, 'editors who have worked on the manuscript',
       'when the author or a reviewer sends a message',
       '[{journal_abbr}] {sender_label} wrote about {manuscript_id}',
       '{sender_label} sent a message about {manuscript_id}, "{manuscript_title}":\n\n{message}\n\n'
       'Reply here:\n{thread_url}',
       ('sender_label', 'manuscript_id', 'manuscript_title', 'message', 'thread_url')),
    _d('editor_new_reviewer_application', 'New reviewer application', EDITORS, 'editors and super admins',
       'when someone applies to become a reviewer',
       'New reviewer application: {applicant_name}',
       '{applicant_name} ({applicant_email}) applied to become a reviewer.\n\nInstitution: '
       '{affiliation}\nExpertise: {expertise}\n\nReview the application:\n{admin_url}',
       ('applicant_name', 'applicant_email', 'affiliation', 'expertise', 'admin_url')),

    # ------------------------------------------------------------- accounts
    _d('welcome', 'Welcome', ACCOUNTS, 'the new user', 'when someone registers',
       'Welcome to {site_name}',
       'Hello {user_name},\n\nThank you for joining {site_name}. Your account is ready.\n\nWith it you '
       'can submit manuscripts, follow them through review, and read the latest issues.\n\nGo to your '
       'dashboard:\n{dashboard_url}\n\n' + SIGN,
       ('user_name', 'dashboard_url')),
    _d('password_reset', 'Password reset', ACCOUNTS, 'the person who asked',
       'when someone asks to reset a forgotten password',
       'Reset your {site_name} password',
       'Hello {user_name},\n\nSomeone (hopefully you) asked to reset the password for your {site_name} '
       'account.\n\nChoose a new password here:\n{reset_url}\n\nThe link works once and expires in a few days. '
       'If you didn’t ask for this, ignore this email and your password stays the same.\n\n' + SIGN,
       ('user_name', 'reset_url')),
    _d('account_invite', 'Account invitation', ACCOUNTS, 'the invited person',
       'when a super admin invites someone from Users & roles',
       'You have been invited to {site_name}',
       'Hello {user_name},\n\nAn account has been created for you on {site_name}.\n\nSet your password '
       'to sign in:\n{set_password_url}\n\n' + SIGN,
       ('user_name', 'set_password_url')),
])

SAMPLE = {
    'site_name': 'Jos eJournals', 'journal_name': 'Jos Journal of the English Language',
    'journal_abbr': 'JJEL', 'contact_email': 'info@josejournals.com',
    'editor_signature': 'The Editorial Office\nJos Journal of the English Language',
    'author_name': 'Dr Ada Eze', 'reviewer_name': 'Prof. Bala Pam', 'applicant_name': 'Dr Ngozi Okafor',
    'applicant_email': 'ngozi@example.edu', 'user_name': 'Ada', 'reviewer_email': 'bala@example.edu',
    'manuscript_id': 'MS-2026-0014', 'manuscript_title': 'Tone and Meaning in Hausa Radio Drama',
    'article_title': 'Tone and Meaning in Hausa Radio Drama', 'issue_label': ', Vol. 2, No. 1',
    'submission_url': 'https://josejournals.com/submissions/14/',
    'admin_url': 'https://josejournals.com/console/submissions/14',
    'review_url': 'https://josejournals.com/guest-review/…', 'article_url': 'https://josejournals.com/articles/31/',
    'payment_url': 'https://josejournals.com/submissions/14/pay/', 'dashboard_url': 'https://josejournals.com/dashboard/',
    'set_password_url': 'https://josejournals.com/password-reset-confirm/…',
    'assigned_on': '3 December 2026', 'recipient_name': 'Dr Ada Eze', 'sender_label': 'Reviewer 2',
    'message': 'Could you send the tables as a separate file?', 'author_notes': 'Addressed both reviewers’ comments on §3.',
    'proof_outcome': 'Proof approved',
    'reset_url': 'https://josejournals.com/password-reset-confirm/MQ/abc-123/', 'thread_url': 'https://josejournals.com/submissions/14/', 'amount': 'NGN 25,000.00', 'revision_due': '2 February 2027', 'expires_on': '3 March 2027', 'recommendation': 'Minor revisions',
    'deadline': 'Please submit your review by 31 January 2027.',
    'editor_note': 'A note from the editors:\nPlease tighten the literature review and add page numbers to quotations.',
    'reviews': 'Reviewer 1 — Minor revisions\nA careful study. Section 3 needs clearer examples.\n\n'
               'Reviewer 2 — Accept\nWell argued and clearly written.',
    'access_instructions': 'Set your password to sign in:\nhttps://josejournals.com/password-reset-confirm/…',
    'amended_note': 'The reviewer also uploaded an annotated copy of the manuscript.',
    'affiliation': 'Ahmadu Bello University', 'expertise': 'Syntax, Sociolinguistics',
}


# ------------------------------------------------------------------ resolving

def get_template(key, journal=None):
    """The subject/body/enabled in force for ``key`` (and ``journal``).

    Journal override → all-journals edit → code default.
    """
    from .models import EmailTemplate
    default = REGISTRY[key]
    rows = {t.journal_id: t for t in EmailTemplate.objects.filter(key=key, journal__in=[journal] if journal else [])}
    row = rows.get(journal.pk) if journal else None
    if row is None:
        row = EmailTemplate.objects.filter(key=key, journal__isnull=True).first()
    if row is None:
        return {'subject': default.subject, 'body': default.body, 'enabled': True, 'source': 'default'}
    return {'subject': row.subject, 'body': row.body, 'enabled': row.enabled,
            'source': 'journal' if row.journal_id else 'all'}


_PLACEHOLDER = re.compile(r'\{([a-z_]+)\}')


def fill(text, values):
    """Replace known ``{placeholders}``; leave unknown ones visible so mistakes show."""
    return _PLACEHOLDER.sub(lambda m: str(values[m.group(1)]) if m.group(1) in values else m.group(0), text)


def _tidy(text):
    text = re.sub(r'[ \t]+\n', '\n', text)
    return re.sub(r'\n{3,}', '\n\n', text).strip()


def base_context(journal=None):
    from .models import SiteSettings
    site = SiteSettings.objects.first()
    site_name = 'Jos eJournals'
    name = journal.name if journal else site_name
    return {
        'site_name': site_name,
        'journal_name': name,
        'journal_abbr': (journal.short_name if journal else 'Jos eJournals'),
        'contact_email': (journal.contact_email if journal and journal.contact_email else
                          (site.contact_email if site else settings.DEFAULT_FROM_EMAIL)),
        'editor_signature': f"The Editorial Office\n{name}",
    }


def render(key, context, journal=None, template=None):
    """Return ``(subject, text, html)`` for ``key``, or ``None`` if disabled."""
    t = template or get_template(key, journal)
    if not t['enabled']:
        return None
    values = {**base_context(journal), **{k: ('' if v is None else v) for k, v in context.items()}}
    subject = ' '.join(fill(t['subject'], values).split())
    text = _tidy(fill(t['body'], values))
    color = journal.color if journal else '#15202B'
    html_body = render_to_string('emails/_layout.html', {
        'paragraphs': [_paragraph_html(p) for p in text.split('\n\n')],
        'heading': values['journal_name'], 'color': color, 'site_name': values['site_name'],
    })
    return subject, text, html_body


_URL = re.compile(r'(https?://[^\s<]+)')


def _paragraph_html(p):
    """Escape a paragraph; make links clickable; a lone link becomes a button."""
    stripped = p.strip()
    if _URL.fullmatch(stripped):
        url = html.escape(stripped)
        return {'button': url}
    escaped = html.escape(p)
    escaped = _URL.sub(lambda m: f'<a href="{m.group(1)}">{m.group(1)}</a>', escaped)
    return {'html': escaped.replace('\n', '<br>')}


def send_templated_email(key, to, context, journal=None, fail_silently=True):
    """Send email ``key`` to ``to`` (a list). Returns True if it was sent.

    Disabled templates send nothing. Errors are logged; with
    ``fail_silently=False`` they are raised instead.
    """
    to = [addr for addr in to if addr]
    if not to:
        return False
    try:
        rendered = render(key, context, journal)
        if rendered is None:
            return False
        subject, text, html_body = rendered
        msg = EmailMultiAlternatives(subject=subject, body=text, from_email=get_from_email(), to=to)
        msg.attach_alternative(html_body, 'text/html')
        msg.send()
        return True
    except Exception:
        logger.error('Email %s to %s failed', key, to, exc_info=True)
        if not fail_silently:
            raise
        return False


# ------------------------------------------------------------- context helpers

def long_date(d):
    return f"{d.day} {d:%B %Y}"


def days_from_now(days):
    from datetime import timedelta
    from django.utils import timezone
    return long_date(timezone.localdate() + timedelta(days=days))


def note(text, lead='A note from the editors:'):
    """Word an optional editor's note, or return '' when there is none."""
    text = (text or '').strip()
    return f"{lead}\n{text}" if text else ''


def person(user):
    return (user.get_full_name() or user.email) if user else ''


def abs_url(request, path):
    return request.build_absolute_uri(path) if request is not None else path


def submission_context(submission, request=None):
    from django.urls import reverse
    return {
        'author_name': person(submission.author),
        'manuscript_title': submission.title or submission.anonymized_identifier,
        'manuscript_id': submission.anonymized_identifier,
        'submission_url': abs_url(request, reverse('submission_detail', args=[submission.pk])),
        'admin_url': abs_url(request, f'/console/submissions/{submission.pk}'),
    }


def journal_editor_emails(journal, roles=None):
    """Active editors of ``journal`` plus super admins."""
    from django.contrib.auth import get_user_model
    from django.db.models import Q
    from .models import JournalRole
    roles = roles or (JournalRole.ROLE_CHIEF_EDITOR, JournalRole.ROLE_EDITOR)
    User = get_user_model()
    qs = User.objects.filter(is_active=True).filter(
        Q(is_staff=True) | Q(journal_roles__journal=journal, journal_roles__role__in=roles)
    ).distinct()
    return list(qs.values_list('email', flat=True))
