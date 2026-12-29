"""Tests for discovery pages, reference formats, proofs and reviewer certificates."""
import json
import re

from django.contrib.auth import get_user_model
from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import SimpleTestCase, TestCase
from django.utils import timezone

from . import citations
from .models import (
    Article, ArticleAuthor, ArticleMetric, Assignment, GalleyProof, GuestReviewer, IndexingService, Issue, Journal,
    JournalFee, ReviewCertificate, SiteSettings, Submission,
)
from .test_api import ApiTestCase

User = get_user_model()


def pdf(body=b'%PDF-1.4 proof'):
    return SimpleUploadedFile('p.pdf', body, content_type='application/pdf')


class NameTests(SimpleTestCase):
    def test_split_and_slug(self):
        for typed in ('Ada N. Eze', 'Eze, Ada N.', 'Prof. Ada N. Eze', 'Dr Ada N. Eze'):
            self.assertEqual(citations.split_name(typed), ('Ada N.', 'Eze'), typed)
            self.assertEqual(citations.author_slug(typed), 'ada-n-eze')
        self.assertEqual(citations.split_name('Plato'), ('', 'Plato'))
        self.assertEqual(citations.split_name(''), ('', ''))
        self.assertEqual(citations._initials('Mary-Ann K.'), 'M.-A. K.')

    def test_reference_list_drops_numbering_only(self):
        self.assertEqual(citations.reference_list('1. Ake, C. (1979)\n\n[2] Eze\n1984 was a year\n'),
                         ['Ake, C. (1979)', 'Eze', '1984 was a year'])


class DiscoveryTests(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.i1 = self.issue(is_published=True)
        self.i2 = self.issue(is_published=True, number='2')
        self.a1 = self.article(self.i1, status='published')
        self.a2 = self.article(self.i2, status='published')
        ArticleAuthor.objects.create(article=self.a1, name='Bala Pam', email='bala@t.ng', order=1)
        Article.objects.filter(pk=self.a1.pk).update(
            title='Tone in Hausa', keywords='Hausa, tone', page_start='1', page_end='9', doi='10.1/x',
            extracted_citations='1. Ake, C. (1979)\n2. </script><b>x</b>', published_at=timezone.now())
        Article.objects.filter(pk=self.a2.pk).update(title='Drama', keywords='drama, hausa', published_at=timezone.now())
        ArticleMetric.objects.create(article=self.a2, kind='view', date=timezone.localdate(), count=7)
        ArticleMetric.objects.create(article=self.a1, kind='view', date=timezone.localdate(), count=2)
        ArticleMetric.objects.create(article=self.a1, kind='download', date=timezone.localdate(), count=3)

    def pub(self, path):
        r = self.client.get('/api/v1/public/' + path)
        self.assertEqual(r.status_code, 200, path)
        return r.json()

    def test_stats_and_most_read(self):
        d = self.pub('home/')
        self.assertEqual(d['stats'], {'articles': 2, 'authors': 2, 'views': 9, 'downloads': 3})
        self.assertEqual([(a['title'], a['views']) for a in d['most_read']], [('Drama', 7), ('Tone in Hausa', 2)])
        j = self.pub('journals/ja/')
        self.assertEqual(j['stats']['articles'], 2)
        self.assertEqual([(t['name'], t['articles']) for t in j['top_authors']], [('Ada Eze', 2)])
        self.assertEqual(self.pub('journals/jb/')['stats']['articles'], 0)

    def test_article_formats_and_references(self):
        d = self.pub(f'articles/{self.a1.pk}/?count=0')
        self.assertEqual(d['citation'], 'Eze, A., & Pam, B. (2026). Tone in Hausa. Journal A, 1(1), 1–9. https://doi.org/10.1/x')
        self.assertEqual(d['ieee'], 'A. Eze and B. Pam, “Tone in Hausa,” Journal A, vol. 1, no. 1, pp. 1–9, 2026, doi: 10.1/x.')
        self.assertIn('AU  - Eze, Ada\nAU  - Pam, Bala', d['ris'])
        self.assertTrue(d['ris'].startswith('TY  - JOUR'))
        self.assertEqual(d['references'][0], 'Ake, C. (1979)')
        self.assertEqual(d['authors_full'][1]['slug'], 'bala-pam')

    def test_json_ld_is_valid_and_escaped(self):
        Article.objects.filter(pk=self.a1.pk).update(title='A </script><script>alert(1)</script>')
        html = self.client.get(f'/articles/{self.a1.pk}/').content.decode()
        self.assertNotIn('<script>alert(1)', html)
        self.assertNotIn('<b>x</b>', html)
        ld = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', html, re.S).group(1))
        self.assertEqual(ld['headline'], 'A </script><script>alert(1)</script>')
        self.assertEqual(ld['isPartOf']['isPartOf']['volumeNumber'], '1')

    def test_author_page_hides_email(self):
        d = self.pub('authors/bala-pam/')
        self.assertEqual([a['id'] for a in d['articles']], [self.a1.pk])
        self.assertNotIn('bala@t.ng', json.dumps(d))
        self.assertContains(self.client.get('/authors/bala-pam/'), '<h1>Bala Pam</h1>')
        self.assertEqual(self.client.get('/authors/nobody/').status_code, 404)
        Article.objects.update(status='accepted')
        self.assertEqual(self.client.get('/api/v1/public/authors/bala-pam/').status_code, 404)

    def test_search_options(self):
        s = lambda q: [a['title'] for a in self.pub('search/?' + q)['results']]
        self.assertEqual(s('sort=views'), ['Drama', 'Tone in Hausa'])
        self.assertEqual(len(s('q=hausa')), 2)
        self.assertEqual(s('q=hausa&in=title'), ['Tone in Hausa'])
        self.assertEqual(s('keyword=tone'), ['Tone in Hausa'])
        self.assertEqual(len(s('q=hausa&in=bogus')), 2)
        self.assertEqual(self.pub('search/')['keywords'][0]['count'], 2)
        d = self.pub('search/?journal=ja&volume=1')
        self.assertEqual((d['total'], d['volumes']), (2, ['1']))
        self.assertEqual(self.pub('search/?journal=ja&volume=9')['total'], 0)

    def test_issue_neighbours_and_current(self):
        d = self.pub(f'journals/ja/issues/{self.i1.pk}/')
        self.assertEqual((d['newer']['id'], d['older']), (self.i2.pk, None))
        self.assertRedirects(self.client.get('/journals/ja/current-issue/'), f'/journals/ja/issues/{self.i2.pk}/')
        self.assertRedirects(self.client.get('/journals/jb/current-issue/'), '/journals/jb/issues/')

    def test_journal_home_leads_with_the_newest_issue(self):
        d = self.pub('journals/ja/')
        self.assertEqual(d['latest_issue']['id'], self.i2.pk)
        self.assertEqual([i['id'] for i in d['recent_issues']], [self.i2.pk, self.i1.pk])

    def test_fees(self):
        self.assertIsNone(self.pub('journals/ja/fees/')['fee'])
        fee = JournalFee.objects.create(journal=self.ja, amount=30000, is_active=True)
        self.assertEqual(self.pub('journals/ja/fees/')['fee'], 'NGN 30,000.00')
        fee.is_active = False; fee.save()
        self.assertIsNone(self.pub('journals/ja/fees/')['fee'])

    def test_sitemap_and_robots(self):
        draft = self.article(self.issue(number='3'), status='accepted')
        r = self.client.get('/sitemap.xml')
        self.assertContains(r, f'/articles/{self.a1.pk}/</loc>')
        self.assertContains(r, '/journals/ja/fees/')
        self.assertNotContains(r, f'/articles/{draft.pk}/<')
        self.assertContains(self.client.get('/robots.txt'), 'Sitemap: http://testserver/sitemap.xml')

    def test_new_pages_served(self):
        for url in ('/for-editors/', '/verify-certificate/', '/journals/ja/fees/'):
            self.assertContains(self.client.get(url), 'app/site.js', msg_prefix=url)

    def test_unpublished_pdf_is_private(self):
        draft = self.article(self.issue(number='4'), status='accepted')
        url = f'/articles/{draft.pk}/pdf/'
        self.assertEqual(self.client.get(url).status_code, 404)
        self.assertEqual(self.as_(self.reviewer_a).get(url).status_code, 404)
        self.assertEqual(self.as_(self.chief_a).get(url).status_code, 200)
        self.client.logout()
        self.assertEqual(self.client.get(f'/articles/{self.a1.pk}/pdf/').status_code, 200)

    def test_indexing(self):
        self.assertEqual(self.as_(self.chief_a).get('/api/v1/indexing/').status_code, 403)
        c = self.as_(self.admin)
        self.assertEqual(c.post('/api/v1/indexing/', {'name': 'X', 'url': 'javascript:x'}).status_code, 400)
        self.assertEqual(c.post('/api/v1/indexing/', {'name': 'Scholar', 'url': 'https://scholar.google.com', 'journal': ''}).status_code, 201)
        rows = c.post('/api/v1/indexing/', {'name': 'AJOL', 'journal': self.ja.pk}).json()
        self.assertTrue(rows[1]['is_active'])
        names = lambda p: [x['name'] for x in self.pub(p)['indexing']]
        self.assertEqual(names('home/'), ['Scholar'])
        self.assertEqual(names('journals/ja/'), ['Scholar', 'AJOL'])
        self.assertEqual(names('journals/jb/'), ['Scholar'])
        c.patch(f'/api/v1/indexing/{rows[0]["id"]}/', {'is_active': False}, content_type='application/json')
        self.assertEqual(names('home/'), [])
        c.delete(f'/api/v1/indexing/{rows[1]["id"]}/')
        self.assertEqual(IndexingService.objects.count(), 1)


class ProofTests(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.iss = self.issue()
        self.art = self.article(self.iss)
        self.sub = Submission.objects.create(author=self.author, journal=self.ja, title='Tone', status='approved',
                                             document=SimpleUploadedFile('m.docx', b'x'), published_article=self.art)
        self.url = f'/api/v1/articles/{self.art.pk}/proof/'
        self.answer = f'/api/v1/account/submissions/{self.sub.pk}/proof/'

    def send(self, user=None, **kw):
        return self.as_(user or self.managing_a).post(self.url, {'file': pdf(), **kw})

    def reply(self, decision, notes='', user=None):
        return self.as_(user or self.author).post(self.answer, {'decision': decision, 'notes': notes},
                                                  content_type='application/json')

    def publish(self):
        return self.as_(self.chief_a).post(f'/api/v1/issues/{self.iss.pk}/publish/')

    def test_round_trip(self):
        r = self.send(note='Check table 2')
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual(mail.outbox[-1].to, ['author@t.ng'])
        self.assertIn('Check table 2', mail.outbox[-1].body)
        d = self.as_(self.author).get(f'/api/v1/account/submissions/{self.sub.pk}/').json()
        self.assertEqual((d['status_label'], d['needs_action'], d['proof']['status']), ('Proof to check', True, 'sent'))
        self.assertEqual(self.publish().status_code, 400)
        self.assertEqual(self.reply('changes').status_code, 400)          # must say what
        mail.outbox.clear()
        self.assertEqual(self.reply('changes', 'My name is misspelt').status_code, 200)
        to = [a for m in mail.outbox for a in m.to]
        self.assertIn('man.a@t.ng', to); self.assertIn('chief.a@t.ng', to)
        self.assertEqual(self.publish().status_code, 400)
        self.assertEqual(self.reply('approve').status_code, 400)          # nothing open to answer
        self.send(file=pdf(b'%PDF-1.4 corrected'))
        self.assertEqual(self.reply('approve').status_code, 200)
        self.art.refresh_from_db()
        with self.art.file.open('rb') as fh:
            self.assertEqual(fh.read(), b'%PDF-1.4 corrected')            # readers get what was approved
        self.assertEqual(self.publish().status_code, 200)
        self.assertEqual(self.send().status_code, 400)

    def test_permissions(self):
        self.assertEqual(self.send(user=self.associate_a).status_code, 403)
        self.send()
        p = GalleyProof.objects.get()
        self.assertEqual(self.reply('approve', user=self.reviewer_a).status_code, 404)
        self.assertEqual(self.as_(self.reviewer_a).get(f'/proofs/{p.pk}/').status_code, 404)
        self.assertEqual(self.as_(self.author).get(f'/proofs/{p.pk}/').status_code, 200)
        self.assertEqual(self.as_(self.managing_a).get(f'/proofs/{p.pk}/').status_code, 200)
        self.client.logout()
        self.assertEqual(self.client.get(f'/proofs/{p.pk}/').status_code, 302)

    def test_rejects_non_pdf_and_staff_entered_articles(self):
        self.assertEqual(self.send(file=pdf(b'MZ')).status_code, 400)
        other = self.article(self.iss)
        self.assertEqual(self.as_(self.chief_a).post(f'/api/v1/articles/{other.pk}/proof/', {'file': pdf()}).status_code, 400)

    def test_withdraw_unblocks(self):
        self.send(); self.reply('changes', 'x'); self.send()
        self.assertEqual(self.as_(self.chief_a).delete(self.url).status_code, 200)
        self.assertEqual(self.publish().status_code, 200)

    def test_rule_requires_a_proof(self):
        SiteSettings.load(); SiteSettings.objects.update(require_proof_approval=True)
        self.assertEqual(self.publish().status_code, 400)
        self.send(); self.reply('approve')
        self.article(self.iss)                                             # staff-entered: exempt
        self.assertEqual(self.publish().status_code, 200)


class MinimumReviewsTests(ApiTestCase):
    def test_rule(self):
        sub = Submission.objects.create(author=self.author, journal=self.ja, title='T', status='in_review',
                                        document=SimpleUploadedFile('m.docx', b'x'))
        Assignment.objects.create(submission=sub, assigned_to=self.reviewer_a, role='reviewer', status='completed', assigned_by=self.admin)
        post = lambda **d: self.as_(self.chief_a).post(f'/api/v1/submissions/{sub.pk}/decision/', d, content_type='application/json')
        SiteSettings.load(); SiteSettings.objects.update(require_min_reviews=True, reviewers_per_manuscript=2)
        self.assertEqual(self.as_(self.chief_a).get(f'/api/v1/submissions/{sub.pk}/').json()['reviews_short'], 1)
        self.assertIn('1 more review is needed', post(decision='accept').content.decode())
        self.assertEqual(post(decision='revise', notes='x').status_code, 400)
        SiteSettings.objects.update(require_min_reviews=False)
        self.assertEqual(post(decision='accept').status_code, 200)

    def test_desk_reject_still_allowed(self):
        sub = Submission.objects.create(author=self.author, journal=self.ja, title='T', document=SimpleUploadedFile('m.docx', b'x'))
        SiteSettings.load(); SiteSettings.objects.update(require_min_reviews=True)
        r = self.as_(self.chief_a).post(f'/api/v1/submissions/{sub.pk}/decision/', {'decision': 'reject'}, content_type='application/json')
        self.assertEqual(r.status_code, 200)


class CertificateTests(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.reviewer_a.first_name, self.reviewer_a.last_name = 'Rita', 'Ọlá'
        self.reviewer_a.save()
        self.sub = Submission.objects.create(author=self.author, journal=self.ja, title='Secret title',
                                             document=SimpleUploadedFile('m.docx', b'x'))
        self.a = Assignment.objects.create(submission=self.sub, assigned_to=self.reviewer_a, role='reviewer',
                                           status='completed', completed_at=timezone.now(), assigned_by=self.admin)

    def test_download_and_verify(self):
        url = f'/assignments/{self.a.pk}/certificate/'
        r = self.as_(self.reviewer_a).get(url)
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.content.startswith(b'%PDF-'))
        self.as_(self.reviewer_a).get(url)
        cert = ReviewCertificate.objects.get()                             # same one every time
        d = self.client.get('/api/v1/public/certificates/', {'code': cert.code.lower().replace('-', ' ')}).json()
        self.assertTrue(d['valid'])
        self.assertEqual(d['reviewer'], 'Rita Ọlá')
        self.assertNotIn('Secret', json.dumps(d))
        self.assertFalse(self.client.get('/api/v1/public/certificates/?code=AAAA-AAAA').json()['valid'])
        self.assertFalse(self.client.get('/api/v1/public/certificates/').json()['valid'])

    def test_only_the_reviewer_and_only_when_done(self):
        url = f'/assignments/{self.a.pk}/certificate/'
        self.assertEqual(self.as_(self.author).get(url).status_code, 404)
        Assignment.objects.update(status='active')
        self.assertEqual(self.as_(self.reviewer_a).get(url).status_code, 404)
        self.assertEqual(ReviewCertificate.objects.count(), 0)

    def test_guest(self):
        g = GuestReviewer.objects.create(email='g@t.ng', first_name='Gus', last_name='Guest')
        Assignment.objects.create(submission=self.sub, guest_reviewer=g, role='reviewer', status='completed',
                                  completed_at=timezone.now(), access_token='tok9', assigned_by=self.admin)
        d = self.client.get(f'/api/v1/guest/review/{self.sub.pk}/tok9/').json()
        self.assertEqual(self.client.get(d['certificate_url']).status_code, 200)
        self.assertEqual(self.client.get(f'/guest-review/{self.sub.pk}/bad/certificate/').status_code, 404)


class SampleArticleTests(TestCase):
    def test_add_twice_then_clear(self):
        from io import StringIO
        from django.core.management import call_command
        j = Journal.objects.get(slug='jjel')    # the three journals come from a migration
        real = User.objects.create_user('real@t.ng', 'pw')
        issues, users = set(Issue.objects.all()), set(User.objects.all())
        issue = Issue.objects.create(journal=j, volume='1', number='1', year=2020, is_published=True)
        mine = Article.objects.create(title='Real', abstract='x', content='', author=real, journal=j, issue=issue,
                                      status='published', published_at=timezone.now())
        run = lambda *a: call_command('sample_articles', *a, stdout=StringIO())
        run(); run()
        samples = Article.objects.filter(title__startswith='[Sample]')
        self.assertEqual(samples.count(), 6)
        a = samples.first()
        self.assertEqual(self.client.get(f'/articles/{a.pk}/pdf/').status_code, 200)
        card = self.client.get('/api/v1/public/home/').json()['latest_articles'][0]
        self.assertEqual([b['name'] for b in card['bylines']], card['authors'])
        self.assertTrue(all(b['slug'] for b in card['bylines']))
        self.assertTrue(card['issue']['is_published'])
        self.assertIn('cite it. This', card['abstract'])    # paragraphs don't run together
        page = self.client.get(f'/articles/{a.pk}/')
        self.assertContains(page, 'noindex')
        self.assertNotContains(page, 'citation_title')
        self.assertContains(self.client.get(f'/articles/{mine.pk}/'), 'citation_title')
        self.assertNotContains(self.client.get('/sitemap.xml'), f'/articles/{a.pk}/')
        self.assertContains(self.client.get('/sitemap.xml'), f'/articles/{mine.pk}/')
        path, storage = a.file.name, a.file.storage
        run('--clear')
        self.assertFalse(storage.exists(path))
        self.assertEqual(list(Article.objects.all()), [mine])
        self.assertEqual(set(Issue.objects.all()), issues | {issue})
        self.assertEqual(set(User.objects.all()), users)


class ImportIssueTests(ApiTestCase):
    def setUp(self):
        super().setUp()
        import json
        import tempfile
        from pathlib import Path
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)
        self.boss = User.objects.create_superuser('boss@t.ng', 'pw')
        rows = [{'title': f'Paper {p}', 'section': 'Stylistics', 'page_start': p, 'page_end': p, 'pdf': f'{p}.pdf',
                 'authors': [{'name': 'Ada Eze', 'affiliation': 'Jos', 'email': 'ada@t.ng'}], 'keywords': 'a, b',
                 'abstract': 'Less < more', 'references': ['One.', 'Two.']} for p in ('108', '20', '1')]
        for r in rows:
            (self.dir / r['pdf']).write_bytes(b'%PDF-1.4 x')
        (self.dir / 'issue.json').write_text(json.dumps({
            'journal': 'jjel', 'volume': '94', 'number': '1', 'year': 2021, 'published_date': '2021-06-30', 'articles': rows}))

    def run_import(self, *args):
        from io import StringIO
        from django.core.management import call_command
        call_command('import_issue', str(self.dir), *args, stdout=StringIO())
        return Issue.objects.get(journal__slug='jjel', volume='94')

    def test_draft_is_hidden_then_published_quietly_in_page_order(self):
        issue = self.run_import()
        self.assertEqual(self.run_import().articles.count(), 3)     # running it twice adds nothing
        url = f'/api/v1/public/journals/jjel/issues/{issue.pk}/'
        a = issue.articles.get(title='Paper 1')
        self.assertEqual(self.client.get(url).status_code, 404)
        self.assertEqual(self.client.get(f'/api/v1/public/articles/{a.pk}/').status_code, 404)
        self.client.force_login(self.boss)
        mail.outbox.clear()
        self.assertEqual(self.client.post(f'/api/v1/issues/{issue.pk}/publish/').status_code, 200)
        self.assertEqual(mail.outbox, [])
        self.client.logout()
        data = self.client.get(url).json()
        self.assertEqual([x['title'] for x in data['articles']], ['Paper 1', 'Paper 20', 'Paper 108'])
        self.assertEqual(data['issue']['published_date'], '2021-06-30')
        page = self.client.get(f'/api/v1/public/articles/{a.pk}/').json()
        self.assertEqual((page['published_at'][:10], page['references']), ('2021-06-30', ['One.', 'Two.']))
        self.assertIn('Less &lt; more', page['abstract_html'])
        self.assertNotIn('ada@t.ng', str(page))

    def test_publish_flag_and_missing_file(self):
        from django.core.management.base import CommandError
        (self.dir / '20.pdf').unlink()
        with self.assertRaises(CommandError):
            self.run_import()
        self.assertFalse(Issue.objects.filter(volume='94').exists())
        (self.dir / '20.pdf').write_bytes(b'%PDF-1.4 x')
        issue = self.run_import('--publish')
        self.assertTrue(issue.is_published)
        self.assertEqual(issue.articles.filter(status='published').count(), 3)

    def test_journal_setup_only_fills_gaps(self):
        import json
        from io import StringIO
        from django.core.management import call_command
        path = self.dir / 'issue.json'
        data = json.loads(path.read_text())
        data['journal_setup'] = {
            'published_by': 'Faculty of Arts', 'contact_email': 'new@t.ng',
            'board': [{'name': 'Ada Eze', 'position': 'Editor', 'board_role': 'editor_in_chief'}, {'name': 'Bo Ali', 'position': 'Member'}],
            'pages': [{'title': 'Guide', 'slug': 'guide', 'content': '<p>Hi<script>x</script></p>'}]}
        path.write_text(json.dumps(data))
        j = Journal.objects.get(slug='jjel')
        j.board_members.all().delete()
        Journal.objects.filter(pk=j.pk).update(published_by='', contact_email='old@t.ng')

        def run():
            out = StringIO()
            call_command('import_issue', str(self.dir), stdout=out)
            j.refresh_from_db()
            return out.getvalue()
        out = run()
        self.assertEqual((j.published_by, j.contact_email), ('Faculty of Arts', 'old@t.ng'))
        self.assertIn('Kept the contact email already set: old@t.ng', out)
        self.assertEqual(list(j.board_members.order_by('order').values_list('name', flat=True)), ['Ada Eze', 'Bo Ali'])
        self.assertNotIn('<script', j.pages.get(slug='guide').content)
        j.board_members.filter(name='Bo Ali').delete()
        j.pages.filter(slug='guide').update(content='<p>Edited</p>')
        out = run()
        self.assertIn('Kept the editorial board', out)
        self.assertIn('Kept the page', out)
        self.assertEqual(j.board_members.count(), 1)
        self.assertEqual(j.pages.get(slug='guide').content, '<p>Edited</p>')
