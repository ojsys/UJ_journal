"""Add (or remove) clearly labelled sample articles for testing.

    python manage.py sample_articles            # two per journal, each with a PDF
    python manage.py sample_articles --clear    # remove them and their PDFs

Safe on the live site: it only adds records, sends no email, and changes no
journal's profile, board or pages. Every title starts with "[Sample]", the people
and references are obvious placeholders, and search engines are told to skip the
articles (see ``Article.is_sample``). Everything belongs to one account that can't
sign in, which is how ``--clear`` finds it. Running it twice adds nothing new.

The samples go in "Volume 0", so they never become a journal's latest issue.
"""
from io import BytesIO
from unicodedata import normalize
from xml.sax.saxutils import escape

from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from journalapp.models import Article, ArticleAuthor, Issue, Journal

EMAIL = 'sample.author@samples.invalid'     # .invalid can never be a real address
ISSUE = {'volume': '0', 'number': '1'}
ISSUE_TITLE = 'Sample issue for testing'
NOTICE = 'Sample article for testing the website. It is not real research; please do not cite it.'

PEOPLE = {      # names chosen to exercise accents and dotted letters
    'ada': ('Ada Sample', 'Department of Examples, Example University'),
    'sola': ('Ṣọlá Àpẹẹrẹ', 'Institute of Placeholders, Example University'),
    'musa': ('Musa Ɗan Misali', 'Faculty of Testing, Sample College'),
}
SAMPLES = {
    'jjel': [
        ('Greetings and Politeness in a Market Setting', ['ada', 'sola'], 'greetings, politeness, spoken English'),
        ('Reading Aloud in the First-Year Classroom', ['musa'], 'reading, classroom practice, phonology'),
    ],
    'jojwol': [
        ('Voice and Memory in a Folktale Performance', ['sola', 'musa'], 'folktale, performance, oral literature'),
        ('The Narrator Who Forgets: Notes on a Short Story', ['ada'], 'narration, short story, memory'),
    ],
    'humanity': [
        ('Community Meetings and Shared Decisions', ['musa', 'ada', 'sola'], 'community, decision-making, governance'),
        ('What a Local Archive Keeps, and What It Loses', ['sola'], 'archives, local history, preservation'),
    ],
}
SECTIONS = [
    ('Introduction', 'This section stands where an introduction would. It is long enough to show how a paragraph wraps on '
                     'the page, how lines are spaced, and whether accented names such as Ṣọlá and Ẹniọlá print correctly.'),
    ('Method', 'A real article would explain here how the work was done. This one only fills the space, so that editors can '
               'check headings, margins and page breaks before publishing real papers.'),
    ('Findings', 'Nothing was measured and nothing was found. The text is here so that readers can test searching, opening '
                 'and downloading an article from start to finish.'),
    ('Conclusion', 'If you can read this in the downloaded file, the download works.'),
]
REFERENCES = [
    'Example, A. (2020). A placeholder book title. Sample Press.',
    'Placeholder, B., & Example, C. (2021). A placeholder article title. Journal of Examples, 1(2), 3–14.',
    'Sample, D. (2022). Another placeholder title. In E. Example (Ed.), A sample collection (pp. 15–30). Sample Press.',
]


def abstract(title):
    return (f'<p><strong>{NOTICE}</strong></p><p>This abstract stands in for a real one about “{title}”. It gives the page '
            'enough text to show how an abstract looks on a phone and on a computer, and gives the search something to find.</p>')


def build_pdf(journal, title, names):
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.platypus import Paragraph, SimpleDocTemplate
    from journalapp.certificates import _register_fonts
    _register_fonts()

    def p(text, size=11, bold=False, before=0, after=8):
        return Paragraph(escape(normalize('NFC', text)), ParagraphStyle(
            'p', fontName='NotoSerif-Bold' if bold else 'NotoSerif-Regular', fontSize=size, leading=size * 1.45,
            spaceBefore=before, spaceAfter=after))

    def banner(canvas, doc):
        canvas.setFont('NotoSerif-Bold', 9)
        canvas.drawCentredString(A4[0] / 2, A4[1] - 34, 'SAMPLE: FOR TESTING ONLY')
        canvas.drawCentredString(A4[0] / 2, 30, str(doc.page))

    story = [p(journal.name, 10), p(title, 18, True, 6, 6), p(', '.join(names), 12, after=14), p(NOTICE, 10, True, after=14)]
    for heading, text in SECTIONS:
        story += [p(heading, 13, True, 10, 4), p(text), p(text), p(text)]
    story += [p('References', 13, True, 10, 4)] + [p(r, 10) for r in REFERENCES]
    buf = BytesIO()
    SimpleDocTemplate(buf, pagesize=A4, leftMargin=64, rightMargin=64, topMargin=64, bottomMargin=56,
                      title=title, author=', '.join(names)).build(story, onFirstPage=banner, onLaterPages=banner)
    return buf.getvalue()


class Command(BaseCommand):
    help = 'Add clearly labelled sample articles for testing, or remove them with --clear.'

    def add_arguments(self, parser):
        parser.add_argument('--clear', action='store_true', help='Remove every sample article, its PDF and the sample issues.')

    def handle(self, *args, clear=False, **options):
        self.clear() if clear else self.add()

    def add(self):
        owner = get_user_model().objects.filter(email=EMAIL).first() or get_user_model().objects.create_user(
            EMAIL, first_name='Sample', last_name='Author')     # no password, so nobody can sign in as this account
        added = 0
        for slug, rows in SAMPLES.items():
            journal = Journal.objects.filter(slug=slug).first()
            if journal is None:
                self.stdout.write(self.style.WARNING(f'No journal at /journals/{slug}/, so its samples were skipped.'))
                continue
            issue, new = Issue.objects.get_or_create(journal=journal, **ISSUE, defaults={
                'year': timezone.localdate().year, 'title': ISSUE_TITLE, 'description': NOTICE,
                'published_date': timezone.localdate(), 'is_published': True})
            if not new and issue.title != ISSUE_TITLE:
                self.stdout.write(self.style.WARNING(f'{journal.short_name} already has its own Volume 0, so it was skipped.'))
                continue
            for i, (name, people, keywords) in enumerate(rows):
                title = f'[Sample] {name}'
                if Article.objects.filter(author=owner, journal=journal, title=title).exists():
                    continue
                names = [PEOPLE[k][0] for k in people]
                with transaction.atomic():
                    a = Article(title=title, abstract=abstract(name), content='', author=owner, journal=journal, issue=issue,
                                keywords=f'sample, {keywords}', status='published', published_at=timezone.now(),
                                page_start=str(i * 12 + 1), page_end=str(i * 12 + 12),
                                extracted_citations='\n'.join(REFERENCES))
                    a.save()
                    ArticleAuthor.objects.bulk_create([
                        ArticleAuthor(article=a, name=PEOPLE[k][0], affiliation=PEOPLE[k][1], order=n, is_corresponding=n == 0)
                        for n, k in enumerate(people)])
                    a.file.save(f'sample-{slug}-{i + 1}.pdf', ContentFile(build_pdf(journal, title, names)))
                added += 1
                self.stdout.write(f'  {journal.short_name}: {title}  /articles/{a.pk}/')
        self.stdout.write(self.style.SUCCESS(f'Added {added} sample articles.' if added else 'The samples are already there.'))
        self.stdout.write('Remove them with: python manage.py sample_articles --clear')

    def clear(self):
        owner = get_user_model().objects.filter(email=EMAIL).first()
        n = 0
        for a in Article.objects.filter(author=owner) if owner else []:
            if a.file:
                a.file.delete(save=False)
            a.delete()
            n += 1
        for issue in Issue.objects.filter(**ISSUE, title=ISSUE_TITLE):
            if issue.articles.exists():
                self.stdout.write(self.style.WARNING(f'Kept {issue}: it now holds articles that aren’t samples.'))
            else:
                issue.delete()
        if owner:
            if owner.submissions.exists():
                self.stdout.write(self.style.WARNING(f'Kept the account {EMAIL}: it has submissions.'))
            else:
                owner.delete()
        self.stdout.write(self.style.SUCCESS(f'Removed {n} sample articles.'))
