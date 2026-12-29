"""Import a whole back issue from a prepared folder.

    python manage.py import_issue ../jjel-vol4-1-import            # hidden draft
    python manage.py import_issue ../jjel-vol4-1-import --publish  # and make it public

The folder holds ``issue.json`` plus the files it names: one PDF per article and,
optionally, the cover and the whole issue as one PDF. The issue comes in as a
draft that only the console shows, so an editor can check it first.

``issue.json`` may also have a ``journal_setup`` with the journal's publisher and
contact email, its editorial board and its pages. Those are public straight away,
but only fill gaps: whatever the journal already has is kept and reported.

Safe to run again: articles are matched by title within the issue, so nothing is
duplicated and nothing already there is changed. Authors are never emailed.
"""
import json
from datetime import date, datetime, time
from pathlib import Path

from django.contrib.auth import get_user_model
from django.core.files import File
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone
from django.utils.html import escape

from journalapp.models import (
    Article, ArticleAuthor, ArticleCategory, EditorialBoardMember, Issue, Journal, JournalPage,
)
from journalapp.sanitize import clean_html


class Command(BaseCommand):
    help = 'Import a back issue (issue.json and its PDFs) as a hidden draft.'

    def add_arguments(self, parser):
        parser.add_argument('folder')
        parser.add_argument('--publish', action='store_true', help='Make the issue and its articles public.')
        parser.add_argument('--owner', help='Email of the account to file the articles under. Default: the first site owner.')

    def handle(self, *args, folder, publish=False, owner=None, **options):
        base = Path(folder).expanduser().resolve()
        try:
            data = json.loads((base / 'issue.json').read_text(encoding='utf-8'))
        except FileNotFoundError:
            raise CommandError(f'There is no issue.json in {base}.')
        journal = Journal.objects.filter(slug=data['journal']).first()
        if journal is None:
            raise CommandError(f"There is no journal at /journals/{data['journal']}/.")
        User = get_user_model()
        account = (User.objects.filter(email__iexact=owner).first() if owner
                   else User.objects.filter(is_superuser=True, is_active=True).order_by('pk').first())
        if account is None:
            raise CommandError('No account to file the articles under. Give one with --owner someone@example.com.')

        def path(name):
            p = (base / name).resolve()
            if not p.is_relative_to(base) or not p.is_file():
                raise CommandError(f'Missing file: {name}')
            return p
        for name in [a['pdf'] for a in data['articles']] + [data[k] for k in ('cover', 'document') if data.get(k)]:
            path(name)      # check everything before writing anything

        day = date.fromisoformat(data['published_date'])
        when = timezone.make_aware(datetime.combine(day, time(12)))
        added = 0
        with transaction.atomic():
            issue, new = Issue.objects.get_or_create(
                journal=journal, volume=data['volume'], number=data['number'],
                defaults={'year': data['year'], 'title': data.get('title', ''), 'description': data.get('description', ''),
                          'published_date': day, 'is_published': False, 'uploaded_by': account})
            if not new and issue.year != data['year']:
                raise CommandError(f'{issue} already exists with a different year. Nothing was imported.')
            for field, key in (('cover_image', 'cover'), ('document', 'document')):
                if data.get(key) and not getattr(issue, field):
                    self._attach(getattr(issue, field), path(data[key]), f"{journal.slug}-{data['volume']}-{data['number']}")
            for row in data['articles']:
                if issue.articles.filter(title=row['title']).exists():
                    continue
                section = None
                if row.get('section'):
                    section, _ = ArticleCategory.objects.get_or_create(journal=journal, name=row['section'])
                a = Article.objects.create(
                    title=row['title'], abstract=f"<p>{escape(row['abstract'])}</p>", content='', author=account,
                    journal=journal, issue=issue, category=section, keywords=row['keywords'], status='accepted',
                    published_at=when, page_start=row['page_start'], page_end=row['page_end'],
                    extracted_citations='\n'.join(row['references']))
                ArticleAuthor.objects.bulk_create([
                    ArticleAuthor(article=a, order=n, name=x['name'], affiliation=x['affiliation'], email=x['email'])
                    for n, x in enumerate(row['authors'])])
                self._attach(a.file, path(row['pdf']))
                added += 1
            notes = self._set_up(journal, data.get('journal_setup') or {})
            if publish:
                issue.articles.filter(status='accepted').update(status='published')
                issue.is_published = True
                issue.save(update_fields=['is_published'])
        total = issue.articles.count()
        self.stdout.write(self.style.SUCCESS(f'{issue}: added {added} articles, {total} in total.'))
        for note in notes:
            self.stdout.write(note)
        if issue.is_published:
            self.stdout.write(f'Public at /journals/{journal.slug}/issues/{issue.pk}/')
        else:
            self.stdout.write('It is a hidden draft. Check it in the console under Volumes & issues, then publish it there '
                              'or run this again with --publish.')

    @staticmethod
    def _set_up(journal, setup):
        """Fill in what the journal lacks. Returns a line on each thing added or kept."""
        notes, changed = [], []
        for field in ('published_by', 'contact_email'):
            value, current = setup.get(field), getattr(journal, field)
            if not value or current == value:
                continue
            label = {'published_by': 'publisher', 'contact_email': 'contact email'}[field]
            if current:
                notes.append(f'Kept the {label} already set: {current} (the folder has {value})')
            else:
                setattr(journal, field, value)
                changed.append(field)
                notes.append(f'Set the {label}: {value}')
        if changed:
            journal.save(update_fields=changed)
        board = setup.get('board') or []
        have = set(journal.board_members.values_list('name', flat=True))
        if board and not have:
            EditorialBoardMember.objects.bulk_create(
                [EditorialBoardMember(journal=journal, order=n, **row) for n, row in enumerate(board)])
            notes.append(f'Added {len(board)} editorial board members.')
        elif have and have != {row['name'] for row in board} and board:
            notes.append(f'Kept the editorial board already there ({len(have)} people). To use the one in the folder, '
                         'remove them in the console and run this again.')
        for n, row in enumerate(setup.get('pages') or [], 1):
            page, new = JournalPage.objects.get_or_create(journal=journal, slug=row['slug'], defaults={
                'title': row['title'], 'content': clean_html(row['content']), 'order': n})
            if new:
                notes.append(f'Added the page "{page.title}".')
            elif page.content != clean_html(row['content']):
                notes.append(f'Kept the page "{page.title}" already there.')
        return notes

    @staticmethod
    def _attach(field, source, prefix=''):
        with source.open('rb') as f:
            field.save(f'{prefix}{source.suffix}' if prefix else source.name, File(f))
