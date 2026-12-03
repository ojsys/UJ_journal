"""Sort existing messages into private threads.

Before threads existed, a message with no recipient was shown to everyone on
the submission — author and every reviewer — under the sender's real name,
which broke blind review. Here each message goes to the one thread it belongs
in. Group messages from editors become editors-only notes, since there's no
way to know which single party they were meant for.
"""
from django.db import migrations

EDITORIAL = ('chief_editor', 'editor', 'managing_editor')


def forwards(apps, schema_editor):
    Message = apps.get_model('journalapp', 'SubmissionMessage')
    Assignment = apps.get_model('journalapp', 'Assignment')
    JournalRole = apps.get_model('journalapp', 'JournalRole')
    for m in Message.objects.select_related('submission', 'sender', 'recipient'):
        sub = m.submission
        reviewers = set(Assignment.objects.filter(submission=sub, assigned_to__isnull=False)
                        .values_list('assigned_to_id', flat=True))

        def is_editor(user):
            return bool(user) and (user.is_staff or JournalRole.objects.filter(
                user=user, journal_id=sub.journal_id, role__in=EDITORIAL).exists())

        sender_editor = is_editor(m.sender)
        if not sender_editor and m.sender_id == sub.author_id:
            thread, from_editor = 'author', False
        elif not sender_editor and m.sender_id in reviewers:
            thread, from_editor = f'user-{m.sender_id}', False
        elif m.recipient_id and m.recipient_id == sub.author_id:
            thread, from_editor = 'author', True
        elif m.recipient_id in reviewers:
            thread, from_editor = f'user-{m.recipient_id}', True
        else:
            thread, from_editor = 'office', True
        Message.objects.filter(pk=m.pk).update(thread=thread, from_editor=from_editor)


class Migration(migrations.Migration):
    dependencies = [('journalapp', '0023_message_threads')]
    operations = [migrations.RunPython(forwards, migrations.RunPython.noop)]
