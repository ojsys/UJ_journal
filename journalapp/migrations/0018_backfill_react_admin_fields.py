"""Fill the fields added in 0017 from data that already exists.

* Board members get a ``board_role`` inferred from their free-text position
  (falling back to their old section), and a leading honorific is moved from
  ``name`` into ``title``.
* JOJWOL gets its terracotta accent; every other journal keeps the default blue.
* Every existing article gets a one-line byline from the account that entered it,
  so the public site never shows an article with no authors.
"""
from django.db import migrations

HONORIFICS = ('Prof.', 'Prof', 'Professor', 'Dr.', 'Dr', 'Mr.', 'Mrs.', 'Ms.', 'Miss', 'Rev.')


def infer_board_role(position, section):
    p = (position or '').lower()
    if 'chief' in p:
        return 'editor_in_chief'
    if 'managing' in p:
        return 'managing_editor'
    if 'assistant' in p:
        return 'assistant'
    if 'associate' in p or 'deputy' in p:
        return 'associate_editor'
    if 'advisory' in p or section == 'advisory':
        return 'advisory'
    if 'consult' in p or section == 'consultants':
        return 'consultant'
    return 'member'


def forwards(apps, schema_editor):
    Member = apps.get_model('journalapp', 'EditorialBoardMember')
    for m in Member.objects.all():
        m.board_role = infer_board_role(m.position, m.section)
        name = (m.name or '').strip()
        for h in HONORIFICS:
            if name.startswith(h + ' '):
                m.title = h if h.endswith('.') or h in ('Miss', 'Professor') else h + '.'
                m.name = name[len(h):].strip()
                break
        m.save(update_fields=['board_role', 'title', 'name'])

    Journal = apps.get_model('journalapp', 'Journal')
    Journal.objects.filter(slug='jojwol').update(color='#9A3B22')

    Article = apps.get_model('journalapp', 'Article')
    ArticleAuthor = apps.get_model('journalapp', 'ArticleAuthor')
    for a in Article.objects.select_related('author').filter(authors__isnull=True):
        u = a.author
        full = f"{u.first_name} {u.last_name}".strip() or u.email
        ArticleAuthor.objects.create(
            article=a, name=full, email=u.email, is_corresponding=True, order=0
        )


def backwards(apps, schema_editor):
    # Re-attach titles so a rollback doesn't lose them from the visible name.
    Member = apps.get_model('journalapp', 'EditorialBoardMember')
    for m in Member.objects.exclude(title=''):
        m.name = f"{m.title} {m.name}"
        m.save(update_fields=['name'])


class Migration(migrations.Migration):
    dependencies = [('journalapp', '0017_react_admin_foundation')]
    operations = [migrations.RunPython(forwards, backwards)]
