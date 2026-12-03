"""Private message threads on a submission.

Each thread is between the journal's editors and one other party (the author,
or one reviewer), plus an ``office`` thread only editors can read. Nobody
outside the editorial team ever sees another party's thread, and editors are
shown to others as "Editorial office", so blind review holds both ways.
"""
import logging

from django.db.models import Q
from django.urls import reverse

from . import emails
from .models import Assignment, SubmissionMessage
from .permissions import WORKFLOW_ROLES, has_journal_role

logger = logging.getLogger('journalapp')

OFFICE_LABEL = 'Editorial office'
MAX_ATTACHMENT = 10 * 1024 * 1024


def is_editor(user, submission):
    return bool(user and user.is_authenticated and has_journal_role(user, submission.journal, roles=WORKFLOW_ROLES))


def thread_for(submission, user=None, guest=None):
    """The one thread a non-editor may use on ``submission``, or ``None``."""
    if guest is not None:
        if submission.assignments.filter(guest_reviewer=guest).exists():
            return f'guest-{guest.pk}'
        return None
    if user is None or not user.is_authenticated:
        return None
    if user.pk == submission.author_id:
        return SubmissionMessage.THREAD_AUTHOR
    if submission.assignments.filter(assigned_to=user).exists():
        return f'user-{user.pk}'
    return None


def reviewer_numbers(submission):
    """``{thread_key: n}`` so reviewers can be called "Reviewer 1", "Reviewer 2"."""
    out = {}
    for a in submission.assignments.filter(role='reviewer').order_by('assigned_at'):
        key = f'guest-{a.guest_reviewer_id}' if a.guest_reviewer_id else f'user-{a.assigned_to_id}'
        out.setdefault(key, len(out) + 1)
    return out


def threads_for_editor(submission):
    """Every thread an editor can open, with counts. Author first, notes last."""
    msgs = list(submission.messages.values('thread', 'from_editor', 'is_read', 'created_at'))

    def stats(key):
        mine = [m for m in msgs if m['thread'] == key]
        return {
            'count': len(mine),
            'unread': sum(1 for m in mine if not m['from_editor'] and not m['is_read']),
            'last_at': max((m['created_at'] for m in mine), default=None),
        }

    out = [{'key': 'author', 'kind': 'author', 'label': f'Author · {emails.person(submission.author)}', **stats('author')}]
    nums = reviewer_numbers(submission)
    seen = set()
    for a in (submission.assignments.filter(role='reviewer').select_related('assigned_to', 'guest_reviewer')
              .order_by('assigned_at')):
        key = f'guest-{a.guest_reviewer_id}' if a.guest_reviewer_id else f'user-{a.assigned_to_id}'
        if key in seen:
            continue
        seen.add(key)
        st = stats(key)
        if a.status == 'declined' and not st['count']:
            continue
        out.append({'key': key, 'kind': 'reviewer', 'label': f'Reviewer {nums[key]} · {a.reviewer_name}', **st})
    out.append({'key': 'office', 'kind': 'office', 'label': 'Editors only', **stats('office')})
    return out


def can_editor_open(submission, key):
    if key in (SubmissionMessage.THREAD_AUTHOR, SubmissionMessage.THREAD_OFFICE):
        return True
    return any(t['key'] == key for t in threads_for_editor(submission))


def sender_label(message, viewer_is_editor, submission, numbers=None):
    """How a message's sender is named to the person reading it."""
    if message.from_editor:
        if viewer_is_editor:
            return emails.person(message.sender) if message.sender_id else OFFICE_LABEL
        return OFFICE_LABEL
    if message.thread == SubmissionMessage.THREAD_AUTHOR:
        return emails.person(submission.author) if viewer_is_editor else 'You'
    if viewer_is_editor:
        who = message.guest_sender or message.sender
        n = (numbers or reviewer_numbers(submission)).get(message.thread)
        return f"Reviewer {n} · {emails.person(who)}" if n else emails.person(who)
    return 'You'


def message_rows(submission, key, viewer_is_editor, mark_read=True):
    qs = submission.messages.filter(thread=key).select_related('sender', 'guest_sender').order_by('created_at')
    nums = reviewer_numbers(submission)
    rows = [{
        'id': m.pk, 'content': m.content, 'created_at': m.created_at,
        'from_editor': m.from_editor, 'mine': m.from_editor == viewer_is_editor,
        'sender': sender_label(m, viewer_is_editor, submission, nums),
        'attachment_url': m.attachment.url if m.attachment else None,
        'attachment_name': m.attachment.name.rsplit('/', 1)[-1] if m.attachment else None,
    } for m in qs]
    if mark_read:
        # Mark the other side's messages as read by this side.
        qs.filter(from_editor=not viewer_is_editor, is_read=False).update(is_read=True)
    return rows


def validate_attachment(f):
    if f and f.size > MAX_ATTACHMENT:
        return 'Attachments must be 10 MB or smaller.'
    return None


def post(submission, key, content, request, *, user=None, guest=None, from_editor, attachment=None):
    """Save a message and email the other side. Returns the message."""
    m = SubmissionMessage.objects.create(
        submission=submission, thread=key, from_editor=from_editor, content=content.strip(),
        sender=user, guest_sender=guest, attachment=attachment,
    )
    try:
        _notify(m, request)
    except Exception:
        logger.error('Message notification failed for submission %s', submission.pk, exc_info=True)
    return m


def _party_url(request, submission, key):
    if key == SubmissionMessage.THREAD_AUTHOR:
        return request.build_absolute_uri(reverse('submission_detail', args=[submission.pk]))
    kind, _, pk = key.partition('-')
    if kind == 'guest':
        a = (Assignment.objects.filter(submission=submission, guest_reviewer_id=pk).exclude(access_token=None)
             .order_by('-assigned_at').first())
        if a:
            # The same page serves the review and, once it's in, the conversation.
            return request.build_absolute_uri(
                reverse('guest_work_on_submission', args=[submission.pk, a.access_token]) + '#messages')
    return request.build_absolute_uri(reverse('work_on_submission', args=[submission.pk]))


def _party_contact(submission, key):
    if key == SubmissionMessage.THREAD_AUTHOR:
        return emails.person(submission.author), submission.author.email
    kind, _, pk = key.partition('-')
    a = (Assignment.objects.filter(submission=submission, **{'guest_reviewer_id' if kind == 'guest' else 'assigned_to_id': pk})
         .select_related('assigned_to', 'guest_reviewer').first())
    return (a.reviewer_name, a.reviewer_email) if a else (None, None)


def _notify(m, request):
    sub = m.submission
    ctx = {**emails.submission_context(sub, request), 'message': m.content}
    if m.thread == SubmissionMessage.THREAD_OFFICE:
        return
    if m.from_editor:
        name, email = _party_contact(sub, m.thread)
        if email:
            emails.send_templated_email('message_to_party', [email], {
                **ctx, 'recipient_name': name, 'thread_url': _party_url(request, sub, m.thread)}, journal=sub.journal)
        return
    # To the editors who have worked on this manuscript; else the journal's editors.
    from django.contrib.auth import get_user_model
    User = get_user_model()
    acted = set(sub.logs.exclude(user=None).values_list('user_id', flat=True)) | \
        set(sub.assignments.values_list('assigned_by_id', flat=True))
    to = [u.email for u in User.objects.filter(pk__in=acted, is_active=True) if is_editor(u, sub)]
    to = to or emails.journal_editor_emails(sub.journal)
    emails.send_templated_email('editor_new_message', to, {
        **ctx, 'sender_label': sender_label(m, True, sub),
        'thread_url': request.build_absolute_uri(f'/console/submissions/{sub.pk}?thread={m.thread}'),
    }, journal=sub.journal)
