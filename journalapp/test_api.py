"""Tests for the JSON API behind the React admin console."""
import json
import shutil
import tempfile

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.test.client import BOUNDARY, MULTIPART_CONTENT, encode_multipart

from .models import Article, ArticleAuthor, Issue, Journal, JournalRole, Submission, Assignment

User = get_user_model()
MEDIA = tempfile.mkdtemp()


@override_settings(MEDIA_ROOT=MEDIA)
class ApiTestCase(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(MEDIA, ignore_errors=True)

    def setUp(self):
        self.ja = Journal.objects.create(name='Journal A', slug='ja', abbreviation='JA')
        self.jb = Journal.objects.create(name='Journal B', slug='jb', abbreviation='JB')
        self.admin = User.objects.create_user('admin@t.ng', 'pw', is_staff=True, is_superuser=True)
        self.chief_a = self._user('chief.a@t.ng', self.ja, JournalRole.ROLE_CHIEF_EDITOR)
        self.managing_a = self._user('man.a@t.ng', self.ja, JournalRole.ROLE_MANAGING_EDITOR)
        self.associate_a = self._user('assoc.a@t.ng', self.ja, JournalRole.ROLE_EDITOR)
        self.reviewer_a = self._user('rev.a@t.ng', self.ja, JournalRole.ROLE_REVIEWER)
        self.author = User.objects.create_user('author@t.ng', 'pw')

    def _user(self, email, journal, role):
        u = User.objects.create_user(email, 'pw')
        JournalRole.objects.create(user=u, journal=journal, role=role)
        return u

    def as_(self, user):
        self.client.force_login(user)
        return self.client

    def issue(self, journal=None, **kw):
        defaults = dict(journal=journal or self.ja, volume='1', number='1', year=2026, is_published=False)
        defaults.update(kw)
        return Issue.objects.create(**defaults)

    def article(self, issue, with_pdf=True, status='accepted'):
        a = Article.objects.create(
            title='T', abstract='A', content='', author=self.author, journal=issue.journal,
            issue=issue, status=status,
            file=SimpleUploadedFile('a.pdf', b'%PDF-1.4') if with_pdf else None,
        )
        ArticleAuthor.objects.create(article=a, name='Ada Eze')
        return a


class JournalAccessTests(ApiTestCase):
    def test_editor_sees_only_their_journal(self):
        r = self.as_(self.chief_a).get('/api/v1/journals/')
        self.assertEqual([j['slug'] for j in r.json()], ['ja'])

    def test_reviewer_role_grants_no_console_access(self):
        r = self.as_(self.reviewer_a).get('/api/v1/journals/')
        self.assertEqual(r.status_code, 403)

    def test_only_super_admin_creates_journals(self):
        payload = {'name': 'C', 'slug': 'c', 'abbreviation': 'C', 'color': '#1F5C4A'}
        self.assertEqual(self.as_(self.chief_a).post('/api/v1/journals/', payload).status_code, 403)
        r = self.as_(self.admin).post(
            '/api/v1/journals/', {**payload, 'editor_ids': [self.author.pk]}, content_type='application/json')
        self.assertEqual(r.status_code, 201, r.content)
        self.assertTrue(JournalRole.objects.filter(
            user=self.author, journal__slug='c', role=JournalRole.ROLE_CHIEF_EDITOR).exists())

    def test_associate_editor_cannot_edit_journal_details(self):
        r = self.as_(self.associate_a).patch(
            f'/api/v1/journals/{self.ja.pk}/', {'tagline': 'x'}, content_type='application/json')
        self.assertEqual(r.status_code, 403)
        r = self.as_(self.chief_a).patch(
            f'/api/v1/journals/{self.ja.pk}/', {'tagline': 'x'}, content_type='application/json')
        self.assertEqual(r.status_code, 200)

    def test_cannot_read_other_journal(self):
        r = self.as_(self.chief_a).get(f'/api/v1/journals/{self.jb.pk}/')
        self.assertEqual(r.status_code, 403)
        r = self.as_(self.chief_a).get(f'/api/v1/journals/{self.jb.pk}/volumes/')
        self.assertEqual(r.status_code, 403)


class IssueTests(ApiTestCase):
    def test_managing_editor_creates_draft_issue(self):
        r = self.as_(self.managing_a).post('/api/v1/issues/', {
            'journal': self.ja.pk, 'volume': '3', 'number': '1', 'year': 2026}, content_type='application/json')
        self.assertEqual(r.status_code, 201, r.content)
        self.assertFalse(Issue.objects.get(pk=r.json()['id']).is_published)

    def test_associate_editor_cannot_create_issue(self):
        r = self.as_(self.associate_a).post('/api/v1/issues/', {
            'journal': self.ja.pk, 'volume': '3', 'number': '1', 'year': 2026}, content_type='application/json')
        self.assertEqual(r.status_code, 403)

    def test_cannot_create_issue_in_other_journal(self):
        r = self.as_(self.managing_a).post('/api/v1/issues/', {
            'journal': self.jb.pk, 'volume': '3', 'number': '1', 'year': 2026}, content_type='application/json')
        self.assertEqual(r.status_code, 403)

    def test_duplicate_issue_rejected(self):
        self.issue()
        r = self.as_(self.admin).post('/api/v1/issues/', {
            'journal': self.ja.pk, 'volume': '1', 'number': '1', 'year': 2026}, content_type='application/json')
        self.assertEqual(r.status_code, 400)

    def test_publish_blocked_by_missing_pdf(self):
        issue = self.issue()
        self.article(issue, with_pdf=False)
        r = self.as_(self.managing_a).post(f'/api/v1/issues/{issue.pk}/publish/')
        self.assertEqual(r.status_code, 400)
        issue.refresh_from_db()
        self.assertFalse(issue.is_published)

    def test_publish_publishes_articles(self):
        issue = self.issue()
        a = self.article(issue)
        r = self.as_(self.managing_a).post(f'/api/v1/issues/{issue.pk}/publish/')
        self.assertEqual(r.status_code, 200, r.content)
        issue.refresh_from_db(); a.refresh_from_db()
        self.assertTrue(issue.is_published)
        self.assertIsNotNone(issue.published_date)
        self.assertEqual(a.status, 'published')

    def test_volumes_tree(self):
        i1 = self.issue(volume='1', number='1')
        self.issue(volume='2', number='1')
        self.article(i1)
        r = self.as_(self.chief_a).get(f'/api/v1/journals/{self.ja.pk}/volumes/')
        data = r.json()
        self.assertEqual([v['volume'] for v in data], ['2', '1'])
        self.assertEqual(data[1]['issues'][0]['article_count'], 1)

    def test_published_issue_cannot_be_deleted(self):
        issue = self.issue(is_published=True)
        r = self.as_(self.admin).delete(f'/api/v1/issues/{issue.pk}/')
        self.assertEqual(r.status_code, 400)


class ArticleTests(ApiTestCase):
    def test_create_with_pdf_and_authors(self):
        issue = self.issue()
        r = self.as_(self.managing_a).post('/api/v1/articles/', {
            'issue': issue.pk, 'title': 'On Tone', 'abstract': 'Abs', 'keywords': 'tone, Hausa',
            'page_start': '1', 'page_end': '18',
            'authors': json.dumps([
                {'name': 'Ada Eze', 'affiliation': 'UniJos', 'email': 'a@x.ng', 'is_corresponding': True},
                {'name': 'Bala Pam', 'affiliation': 'UniJos'},
            ]),
            'file': SimpleUploadedFile('p.pdf', b'%PDF-1.4', content_type='application/pdf'),
        })
        self.assertEqual(r.status_code, 201, r.content)
        a = Article.objects.get(pk=r.json()['id'])
        self.assertEqual([x.name for x in a.authors.all()], ['Ada Eze', 'Bala Pam'])
        self.assertEqual(a.journal, self.ja)
        self.assertEqual(r.json()['display_status'], 'Ready')

    def test_rejects_non_pdf(self):
        issue = self.issue()
        r = self.as_(self.admin).post('/api/v1/articles/', {
            'issue': issue.pk, 'title': 'X', 'abstract': 'A',
            'authors': json.dumps([{'name': 'A'}]),
            'file': SimpleUploadedFile('p.docx', b'x'),
        })
        self.assertEqual(r.status_code, 400)

    def test_draft_and_missing_pdf_statuses(self):
        issue = self.issue()
        r = self.as_(self.admin).post('/api/v1/articles/', {
            'issue': issue.pk, 'title': 'X', 'abstract': 'A', 'draft': True,
            'authors': [{'name': 'A'}]}, content_type='application/json')
        self.assertEqual(r.json()['display_status'], 'Draft')
        r = self.as_(self.admin).post('/api/v1/articles/', {
            'issue': issue.pk, 'title': 'Y', 'abstract': 'A',
            'authors': [{'name': 'A'}]}, content_type='application/json')
        self.assertEqual(r.json()['display_status'], 'Missing PDF')

    def test_cannot_add_article_to_other_journal(self):
        issue = self.issue(journal=self.jb)
        r = self.as_(self.managing_a).post('/api/v1/articles/', {
            'issue': issue.pk, 'title': 'X', 'abstract': 'A',
            'authors': [{'name': 'A'}]}, content_type='application/json')
        self.assertEqual(r.status_code, 403)


class UserRoleTests(ApiTestCase):
    def test_only_super_admin_lists_full_users(self):
        r = self.as_(self.chief_a).get('/api/v1/users/?q=author')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(set(r.json()[0].keys()), {'id', 'name', 'email'})
        r = self.as_(self.admin).get('/api/v1/users/?q=author')
        self.assertIn('roles', r.json()[0])

    def test_replace_roles(self):
        r = self.as_(self.admin).put(f'/api/v1/users/{self.author.pk}/roles/', {
            'is_super_admin': False,
            'roles': [{'journal': self.ja.pk, 'role': 'editor'}, {'journal': self.jb.pk, 'role': 'reviewer'}],
        }, content_type='application/json')
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(
            set(self.author.journal_roles.values_list('journal__slug', 'role')),
            {('ja', 'editor'), ('jb', 'reviewer')})
        r = self.as_(self.admin).put(f'/api/v1/users/{self.author.pk}/roles/', {
            'is_super_admin': False, 'roles': []}, content_type='application/json')
        self.assertFalse(self.author.journal_roles.exists())

    def test_cannot_remove_own_super_admin(self):
        r = self.as_(self.admin).put(f'/api/v1/users/{self.admin.pk}/roles/', {
            'is_super_admin': False, 'roles': []}, content_type='application/json')
        self.assertEqual(r.status_code, 400)

    def test_cannot_deactivate_self(self):
        r = self.as_(self.admin).post(f'/api/v1/users/{self.admin.pk}/active/', {'is_active': False},
                                      content_type='application/json')
        self.assertEqual(r.status_code, 400)

    def test_invite_creates_invited_user(self):
        r = self.as_(self.admin).post('/api/v1/users/invite/', {'email': 'new@t.ng', 'first_name': 'N'},
                                      content_type='application/json')
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual(r.json()['status'], 'Invited')

    def test_non_admin_cannot_change_roles(self):
        r = self.as_(self.chief_a).put(f'/api/v1/users/{self.author.pk}/roles/', {
            'is_super_admin': True, 'roles': []}, content_type='application/json')
        self.assertEqual(r.status_code, 403)


class BlindReviewTests(ApiTestCase):
    def test_reviewer_pool_role_does_not_unblind_author(self):
        sub = Submission.objects.create(
            author=self.author, journal=self.ja, title='S',
            document=SimpleUploadedFile('s.docx', b'x'))
        self.assertTrue(sub.is_author_hidden_from(self.reviewer_a))
        self.assertFalse(sub.is_author_hidden_from(self.associate_a))


class MeTests(ApiTestCase):
    def test_me_anonymous(self):
        self.assertEqual(self.client.get('/api/v1/me/').json(), {'authenticated': False})

    def test_me_roles(self):
        data = self.as_(self.managing_a).get('/api/v1/me/').json()
        self.assertFalse(data['is_super_admin'])
        self.assertEqual(data['journals'][0]['roles'], ['managing_editor'])

    def test_console_shell_served(self):
        r = self.client.get('/console/journals')
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, 'id="root"')


# ---------------------------------------------------------------- dashboard

from datetime import timedelta  # noqa: E402

from django.utils import timezone  # noqa: E402

from .models import ArticleMetric, EditorialBoardMember, ReviewRound, SubmissionLog  # noqa: E402


class DashboardTests(ApiTestCase):
    def sub(self, journal=None, status='pending', **kw):
        return Submission.objects.create(
            author=self.author, journal=journal or self.ja, title='S', status=status,
            document=SimpleUploadedFile('s.docx', b'x'), **kw)

    def test_scoped_to_users_journals(self):
        self.sub(self.ja)
        self.sub(self.jb)
        data = self.as_(self.chief_a).get('/api/v1/dashboard/').json()
        self.assertEqual(data['stats']['submissions'], 1)
        data = self.as_(self.admin).get('/api/v1/dashboard/').json()
        self.assertEqual(data['stats']['submissions'], 2)
        data = self.as_(self.admin).get(f'/api/v1/dashboard/?journal={self.jb.pk}').json()
        self.assertEqual(data['stats']['submissions'], 1)

    def test_reviewer_role_gets_no_dashboard(self):
        self.assertEqual(self.as_(self.reviewer_a).get('/api/v1/dashboard/').status_code, 403)

    def test_tasks_and_pipeline(self):
        self.sub(status='pending')
        ready = self.sub(status='in_review')
        rnd = ReviewRound.objects.create(submission=ready, number=1)
        Assignment.objects.create(submission=ready, assigned_to=self.reviewer_a, role='reviewer',
                                  status='completed', review_round=rnd, assigned_by=self.admin)
        late = self.sub(status='in_review')
        a = Assignment.objects.create(submission=late, assigned_to=self.reviewer_a, role='reviewer',
                                      status='active', assigned_by=self.admin,
                                      review_round=ReviewRound.objects.create(submission=late, number=1))
        Assignment.objects.filter(pk=a.pk).update(assigned_at=timezone.now() - timedelta(days=40))
        issue = self.issue()
        self.article(issue, with_pdf=False)

        data = self.as_(self.chief_a).get('/api/v1/dashboard/').json()
        kinds = {t['kind']: t['count'] for t in data['tasks']}
        self.assertEqual(kinds['desk_check'], 1)
        self.assertEqual(kinds['decide'], 1)
        self.assertEqual(kinds['overdue'], 1)
        self.assertEqual(kinds['missing_pdf'], 1)
        stages = {s['key']: s['count'] for s in data['stages']}
        self.assertEqual(stages['new'], 1)
        self.assertEqual(stages['review'], 1)
        self.assertEqual(stages['reviews_in'], 1)
        self.assertEqual(stages['scheduled'], 1)

    def test_decision_stats(self):
        s1 = self.sub(status='approved')
        self.sub(status='rejected')
        SubmissionLog.objects.create(submission=s1, action='Submission approved')
        Submission.objects.filter(pk=s1.pk).update(submitted_at=timezone.now() - timedelta(days=10))
        data = self.as_(self.admin).get('/api/v1/dashboard/?period=all').json()
        self.assertEqual(data['stats']['acceptance_rate'], 50)
        self.assertEqual(data['stats']['median_days_to_decision'], 10)

    def test_metrics_counted_and_ranked(self):
        issue = self.issue(is_published=True)
        art = self.article(issue, status='published')
        ua = {'HTTP_USER_AGENT': 'Mozilla/5.0'}
        # The page shell doesn't count; the React page's API call does, bots excluded.
        self.client.get(f'/articles/{art.pk}/', **ua)
        self.client.get(f'/api/v1/public/articles/{art.pk}/', **ua)
        self.client.get(f'/api/v1/public/articles/{art.pk}/', HTTP_USER_AGENT='Googlebot/2.1')
        r = self.client.get(f'/articles/{art.pk}/pdf/', **ua)
        self.assertEqual(r['Content-Type'], 'application/pdf')
        self.assertEqual(b''.join(r.streaming_content), b'%PDF-1.4')
        data = self.as_(self.admin).get('/api/v1/dashboard/').json()
        self.assertEqual(data['top'][0]['views'], 1)
        self.assertEqual(data['top'][0]['downloads'], 1)
        self.assertEqual(data['stats']['downloads'], 1)

    def test_unpublished_article_not_counted(self):
        art = self.article(self.issue(), status='accepted')
        self.client.get(f'/articles/{art.pk}/pdf/', HTTP_USER_AGENT='Mozilla/5.0')
        self.assertFalse(ArticleMetric.objects.exists())


# ---------------------------------------------------------- editorial board

class BoardTests(ApiTestCase):
    def test_groups_include_empty_roles(self):
        EditorialBoardMember.objects.create(journal=self.ja, name='Ada Eze', title='Prof.',
                                            board_role='editor_in_chief', position='Editor-in-Chief')
        data = self.as_(self.associate_a).get(f'/api/v1/journals/{self.ja.pk}/board/').json()
        self.assertFalse(data['can_edit'])
        self.assertEqual(len(data['groups']), len(EditorialBoardMember.BOARD_ROLE_CHOICES))
        self.assertEqual(data['groups'][0]['members'][0]['display_name'], 'Prof. Ada Eze')

    def test_only_chief_edits(self):
        payload = {'journal': self.ja.pk, 'name': 'X', 'board_role': 'member'}
        self.assertEqual(self.as_(self.managing_a).post('/api/v1/board/', payload,
                                                        content_type='application/json').status_code, 403)
        r = self.as_(self.chief_a).post('/api/v1/board/', payload, content_type='application/json')
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual(r.json()['position'], 'Member')

    def test_cannot_edit_other_journals_board(self):
        m = EditorialBoardMember.objects.create(journal=self.jb, name='B', position='Member')
        r = self.as_(self.chief_a).patch(f'/api/v1/board/{m.pk}/', {'name': 'Z'}, content_type='application/json')
        self.assertEqual(r.status_code, 403)
        r = self.as_(self.chief_a).post('/api/v1/board/', {'journal': self.jb.pk, 'name': 'X'},
                                        content_type='application/json')
        self.assertEqual(r.status_code, 403)

    def test_linking_account_grants_matching_role(self):
        r = self.as_(self.chief_a).post('/api/v1/board/', {
            'journal': self.ja.pk, 'name': 'Author Person', 'board_role': 'managing_editor',
            'user': self.author.pk}, content_type='application/json')
        self.assertEqual(r.status_code, 201, r.content)
        self.assertTrue(JournalRole.objects.filter(
            user=self.author, journal=self.ja, role=JournalRole.ROLE_MANAGING_EDITOR).exists())
        # Advisory members get no admin role.
        self.as_(self.chief_a).post('/api/v1/board/', {
            'journal': self.ja.pk, 'name': 'Adv', 'board_role': 'advisory', 'user': self.outsider_user().pk},
            content_type='application/json')
        self.assertFalse(JournalRole.objects.filter(user__email='out@t.ng').exists())

    def outsider_user(self):
        return User.objects.create_user('out@t.ng', 'pw')

    def test_orcid_validated(self):
        r = self.as_(self.chief_a).post('/api/v1/board/', {
            'journal': self.ja.pk, 'name': 'X', 'orcid': '1234'}, content_type='application/json')
        self.assertEqual(r.status_code, 400)
        r = self.as_(self.chief_a).post('/api/v1/board/', {
            'journal': self.ja.pk, 'name': 'X', 'orcid': 'https://orcid.org/0000-0002-1825-009X'},
            content_type='application/json')
        self.assertEqual(r.json()['orcid'], '0000-0002-1825-009X')

    def test_reorder(self):
        a = EditorialBoardMember.objects.create(journal=self.ja, name='A', position='M', order=0)
        b = EditorialBoardMember.objects.create(journal=self.ja, name='B', position='M', order=1)
        r = self.as_(self.chief_a).post(f'/api/v1/journals/{self.ja.pk}/board/reorder/',
                                        {'ids': [b.pk, a.pk]}, content_type='application/json')
        self.assertEqual(r.status_code, 200)
        a.refresh_from_db(); b.refresh_from_db()
        self.assertEqual((b.order, a.order), (0, 1))
        other = EditorialBoardMember.objects.create(journal=self.jb, name='O', position='M')
        r = self.as_(self.chief_a).post(f'/api/v1/journals/{self.ja.pk}/board/reorder/',
                                        {'ids': [other.pk]}, content_type='application/json')
        self.assertEqual(r.status_code, 400)

    def test_photo_upload_and_remove(self):
        from io import BytesIO
        from PIL import Image
        buf = BytesIO(); Image.new('RGB', (4, 4)).save(buf, 'PNG')
        r = self.as_(self.chief_a).post('/api/v1/board/', {
            'journal': self.ja.pk, 'name': 'P', 'board_role': 'member',
            'photo': SimpleUploadedFile('p.png', buf.getvalue(), content_type='image/png')})
        self.assertEqual(r.status_code, 201, r.content)
        self.assertTrue(r.json()['photo_url'])
        r = self.as_(self.chief_a).patch(f"/api/v1/board/{r.json()['id']}/", {'remove_photo': True},
                                         content_type='application/json')
        self.assertIsNone(r.json()['photo_url'])


# ------------------------------------------------------------------ reviewers

from django.core import mail  # noqa: E402

from .models import GuestReviewer, Profile, ReviewerApplication  # noqa: E402


class ReviewerPoolTests(ApiTestCase):
    def setUp(self):
        super().setUp()
        p = self.reviewer_a.profile
        p.expertise_areas = 'Phonology, Nigerian English'
        p.affiliation = 'UniJos'
        p.save()
        self.guest = GuestReviewer.objects.create(
            email='g@t.ng', first_name='Gus', last_name='Guest', expertise_areas='Orature')
        self.guest.journals.add(self.jb)

    def pool(self, user=None, qs=''):
        return self.as_(user or self.admin).get(f'/api/v1/reviewers/{qs}').json()

    def test_pool_lists_both_kinds(self):
        data = self.pool()
        keys = {r['key'] for r in data['reviewers']}
        self.assertIn(f'user-{self.reviewer_a.pk}', keys)
        self.assertIn(f'guest-{self.guest.pk}', keys)
        self.assertEqual(data['expertise'], ['Nigerian English', 'Orature', 'Phonology'])
        row = next(r for r in data['reviewers'] if r['kind'] == 'user')
        self.assertEqual([j['short_name'] for j in row['journals']], ['JA'])
        self.assertEqual(row['status'], 'ok')

    def test_filters(self):
        self.assertEqual(len(self.pool(qs='?expertise=orature')['reviewers']), 1)
        self.assertEqual(len(self.pool(qs=f'?journal={self.jb.pk}')['reviewers']), 1)
        self.assertEqual(len(self.pool(qs='?q=unijos')['reviewers']), 1)

    def test_capacity_and_leave(self):
        for i in range(3):
            s = Submission.objects.create(author=self.author, journal=self.ja, title=f'S{i}',
                                          document=SimpleUploadedFile('s.docx', b'x'))
            Assignment.objects.create(submission=s, assigned_to=self.reviewer_a, role='reviewer',
                                      status='active', assigned_by=self.admin)
        row = next(r for r in self.pool()['reviewers'] if r['kind'] == 'user')
        self.assertEqual((row['active'], row['status']), (3, 'full'))
        r = self.as_(self.admin).patch(f'/api/v1/reviewers/guest/{self.guest.pk}/', {
            'on_leave_until': str(timezone.localdate() + timedelta(days=10))}, content_type='application/json')
        self.assertEqual(r.json()['status'], 'leave')

    def test_only_workflow_editors(self):
        self.assertEqual(self.as_(self.managing_a).get('/api/v1/reviewers/').status_code, 403)
        self.assertEqual(self.as_(self.reviewer_a).get('/api/v1/reviewers/').status_code, 403)
        self.assertEqual(self.as_(self.associate_a).get('/api/v1/reviewers/').status_code, 200)

    def test_add_guest_sends_invite(self):
        r = self.as_(self.chief_a).post('/api/v1/reviewers/', {
            'email': 'New@T.ng', 'first_name': 'New', 'expertise': 'ELT', 'journals': [self.ja.pk]},
            content_type='application/json')
        self.assertEqual(r.status_code, 201, r.content)
        g = GuestReviewer.objects.get(email='new@t.ng')
        self.assertEqual(list(g.journals.all()), [self.ja])
        self.assertEqual(len(mail.outbox), 1)

    def test_add_guest_rejects_existing_account(self):
        r = self.as_(self.admin).post('/api/v1/reviewers/', {
            'email': self.author.email, 'first_name': 'A'}, content_type='application/json')
        self.assertEqual(r.status_code, 400)

    def test_add_existing_account(self):
        r = self.as_(self.chief_a).post('/api/v1/reviewers/', {
            'user': self.author.pk, 'journals': [self.ja.pk], 'expertise': 'Stylistics'},
            content_type='application/json')
        self.assertEqual(r.status_code, 201, r.content)
        self.assertTrue(JournalRole.objects.filter(user=self.author, journal=self.ja, role='reviewer').exists())
        self.assertEqual(Profile.objects.get(user=self.author).expertise_areas, 'Stylistics')

    def test_editor_cannot_add_to_other_journal(self):
        r = self.as_(self.chief_a).post('/api/v1/reviewers/', {
            'user': self.author.pk, 'journals': [self.jb.pk]}, content_type='application/json')
        self.assertEqual(r.status_code, 403)

    def test_edit_only_touches_own_journals(self):
        # chief_a runs JA only: adding JA to the guest must keep JB untouched,
        # and an attempt to drop JB is ignored.
        r = self.as_(self.chief_a).patch(f'/api/v1/reviewers/guest/{self.guest.pk}/', {
            'journals': [self.ja.pk], 'expertise': ['Orature', 'Folklore']}, content_type='application/json')
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual({j.slug for j in self.guest.journals.all()}, {'ja', 'jb'})
        self.assertEqual(r.json()['expertise'], ['Orature', 'Folklore'])

    def test_edit_user_reviewer_journals(self):
        r = self.as_(self.admin).patch(f'/api/v1/reviewers/user/{self.reviewer_a.pk}/', {
            'journals': [self.jb.pk]}, content_type='application/json')
        self.assertEqual([j['short_name'] for j in r.json()['journals']], ['JB'])


class ReviewerApplicationTests(ApiTestCase):
    def app(self, email='applicant@t.ng', journals=None):
        a = ReviewerApplication.objects.create(
            first_name='Ann', last_name='Plicant', email=email, affiliation='ABU Zaria',
            position='Lecturer', qualifications='PhD', expertise_areas='Syntax', statement='Keen')
        a.journals_of_interest.set(journals or [self.ja])
        return a

    def decide(self, a, decision, notes='', user=None):
        return self.as_(user or self.chief_a).post(
            f'/api/v1/reviewer-applications/{a.pk}/decide/', {'decision': decision, 'notes': notes},
            content_type='application/json')

    def test_editor_sees_only_their_journals(self):
        self.app(journals=[self.jb])
        mine = self.app(email='mine@t.ng')
        data = self.as_(self.chief_a).get('/api/v1/reviewer-applications/').json()
        self.assertEqual([a['id'] for a in data], [mine.pk])

    def test_approve_as_user_grants_reviewer_role(self):
        a = self.app()
        r = self.decide(a, 'approve_user')
        self.assertEqual(r.status_code, 200, r.content)
        user = User.objects.get(email='applicant@t.ng')
        self.assertTrue(JournalRole.objects.filter(user=user, journal=self.ja, role='reviewer').exists())
        self.assertEqual(user.profile.expertise_areas, 'Syntax')
        self.assertEqual(r.json()['application']['status'], 'approved')

    def test_approve_as_guest(self):
        a = self.app()
        self.assertEqual(self.decide(a, 'approve_guest').status_code, 200)
        g = GuestReviewer.objects.get(email='applicant@t.ng')
        self.assertEqual(list(g.journals.all()), [self.ja])

    def test_reject_and_no_double_decision(self):
        a = self.app()
        self.assertEqual(self.decide(a, 'reject').status_code, 200)
        self.assertEqual(self.decide(a, 'approve_user').status_code, 400)

    def test_more_info_keeps_pending_and_emails(self):
        a = self.app()
        self.assertEqual(self.decide(a, 'more_info').status_code, 400)
        r = self.decide(a, 'more_info', notes='Please send your ORCID.')
        self.assertEqual(r.status_code, 200)
        a.refresh_from_db()
        self.assertEqual(a.status, 'pending')
        self.assertIn('Please send your ORCID.', a.review_notes)
        self.assertEqual(mail.outbox[-1].to, ['applicant@t.ng'])


# ------------------------------------------------------------ email templates

from . import emails as email_registry  # noqa: E402
from .models import EmailTemplate  # noqa: E402


class EmailTemplateTests(ApiTestCase):
    def send(self, journal=None):
        mail.outbox.clear()
        email_registry.send_templated_email('decision_rejected', ['a@t.ng'], {
            'author_name': 'Ada', 'manuscript_title': 'T', 'manuscript_id': 'MS-1', 'editor_note': ''},
            journal=journal)
        return mail.outbox[0] if mail.outbox else None

    def test_default_then_global_then_journal_override(self):
        m = self.send(self.ja)
        self.assertEqual(m.subject, '[JA] Decision on MS-1')
        self.assertNotIn('{', m.body)
        self.assertEqual(len(m.alternatives), 1)
        EmailTemplate.objects.create(key='decision_rejected', subject='All: {manuscript_id}', body='Hi {author_name}')
        self.assertEqual(self.send(self.ja).subject, 'All: MS-1')
        EmailTemplate.objects.create(key='decision_rejected', journal=self.ja, subject='JA only', body='x')
        self.assertEqual(self.send(self.ja).subject, 'JA only')
        self.assertEqual(self.send(self.jb).subject, 'All: MS-1')

    def test_disabled_sends_nothing(self):
        EmailTemplate.objects.create(key='decision_rejected', subject='s', body='b', enabled=False)
        self.assertIsNone(self.send(self.ja))

    def test_html_is_escaped(self):
        email_registry.send_templated_email('decision_rejected', ['a@t.ng'], {
            'author_name': '<script>x</script>', 'manuscript_id': 'M'}, journal=self.ja)
        html = mail.outbox[-1].alternatives[0][0]
        self.assertNotIn('<script>', html)
        self.assertIn('&lt;script&gt;', html)

    def test_api_admin_only(self):
        self.assertEqual(self.as_(self.chief_a).get('/api/v1/email-templates/').status_code, 403)
        data = self.as_(self.admin).get('/api/v1/email-templates/').json()
        self.assertEqual(len(data['templates']), len(email_registry.REGISTRY))

    def test_api_save_reset_and_validate(self):
        url = '/api/v1/email-templates/decision_rejected/'
        r = self.as_(self.admin).put(url, {'subject': 'S {nope}', 'body': 'B'}, content_type='application/json')
        self.assertEqual(r.status_code, 400)
        self.assertIn('{nope}', r.json()['body'][0] if isinstance(r.json()['body'], list) else r.json()['body'])
        r = self.as_(self.admin).put(f'{url}?journal={self.ja.pk}', {'subject': 'S', 'body': 'B {author_name}', 'enabled': True},
                                     content_type='application/json')
        self.assertEqual(r.json()['source'], 'journal')
        self.assertTrue(EmailTemplate.objects.filter(journal=self.ja).exists())
        r = self.as_(self.admin).delete(f'{url}?journal={self.ja.pk}')
        self.assertEqual(r.json()['source'], 'default')

    def test_preview_and_test_send(self):
        r = self.as_(self.admin).post('/api/v1/email-templates/welcome/preview/', {
            'subject': 'Hi {user_name}', 'body': 'Body', 'send_test': True}, content_type='application/json')
        self.assertEqual(r.json()['subject'], 'Hi Ada')
        self.assertEqual(mail.outbox[-1].to, [self.admin.email])

    def test_every_default_renders_with_sample(self):
        for key in email_registry.REGISTRY:
            subject, text, html = email_registry.render(key, email_registry.SAMPLE)
            self.assertNotRegex(subject + text, r'\{[a-z_]+\}', key)

    def test_publishing_issue_emails_corresponding_author(self):
        issue = Issue.objects.create(journal=self.ja, volume='1', number='1', year=2026, is_published=False)
        art = Article.objects.create(title='Pub', journal=self.ja, issue=issue, author=self.author, status='accepted',
                                     file=SimpleUploadedFile('a.pdf', b'%PDF-1.4'))
        ArticleAuthor.objects.create(article=art, name='Corr', email='corr@t.ng', is_corresponding=True)
        mail.outbox.clear()
        r = self.as_(self.chief_a).post(f'/api/v1/issues/{issue.pk}/publish/')
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual([m.to for m in mail.outbox], [['corr@t.ng']])


# ------------------------------------------------------------ site settings

from .models import JournalFee, SiteSettings, SubmissionLog  # noqa: E402


class SiteSettingsTests(ApiTestCase):
    url = '/api/v1/settings/'

    def patch_(self, data, user=None):
        return self.as_(user or self.admin).patch(self.url, data, content_type='application/json')

    def test_admin_only(self):
        self.assertEqual(self.as_(self.chief_a).get(self.url).status_code, 403)
        data = self.as_(self.admin).get(self.url).json()
        self.assertEqual(data['settings']['review_days'], 28)
        self.assertIn('paystack', data)
        self.assertEqual(len(data['journals']), Journal.objects.count())
        self.assertEqual(len(self.client.get('/api/v1/payments/').json()['fees']), Journal.objects.count())

    def test_validation(self):
        self.assertEqual(self.patch_({'review_days': 0}).status_code, 400)
        r = self.patch_({'review_days': 21, 'max_active_reviews': 5})
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(SiteSettings.load().review_days, 21)

    def test_max_active_drives_reviewer_capacity(self):
        self.patch_({'max_active_reviews': 1})
        s = Submission.objects.create(author=self.author, journal=self.ja, title='S',
                                      document=SimpleUploadedFile('s.docx', b'x'))
        Assignment.objects.create(submission=s, assigned_to=self.reviewer_a, role='reviewer',
                                  status='active', assigned_by=self.admin)
        rows = self.as_(self.admin).get('/api/v1/reviewers/').json()
        self.assertEqual(rows['max_active'], 1)
        self.assertEqual(next(r for r in rows['reviewers'] if r['id'] == self.reviewer_a.pk)['status'], 'full')

    def test_manuscript_id_style(self):
        self.patch_({'manuscript_id_style': 'journal'})
        s = Submission.objects.create(author=self.author, journal=self.ja, title='S',
                                      document=SimpleUploadedFile('s.docx', b'x'))
        self.assertTrue(s.anonymized_identifier.startswith(f'JA-{timezone.now().year}-'), s.anonymized_identifier)

    def test_ids_never_collide_after_delete(self):
        a = Submission.objects.create(author=self.author, journal=self.ja, title='A', document=SimpleUploadedFile('s.docx', b'x'))
        b = Submission.objects.create(author=self.author, journal=self.ja, title='B', document=SimpleUploadedFile('s.docx', b'x'))
        a.delete()
        c = Submission.objects.create(author=self.author, journal=self.ja, title='C', document=SimpleUploadedFile('s.docx', b'x'))
        self.assertNotEqual(b.anonymized_identifier, c.anonymized_identifier)

    def test_dashboard_uses_rules(self):
        s = Submission.objects.create(author=self.author, journal=self.ja, title='S', status='in_review',
                                      document=SimpleUploadedFile('s.docx', b'x'))
        Assignment.objects.create(submission=s, assigned_to=self.reviewer_a, role='reviewer',
                                  status='active', assigned_by=self.admin)
        r = Submission.objects.create(author=self.author, journal=self.ja, title='R', status='revision_requested',
                                      document=SimpleUploadedFile('s.docx', b'x'))
        log = SubmissionLog.objects.create(submission=r, user=self.admin, action='Revision requested')
        SubmissionLog.objects.filter(pk=log.pk).update(timestamp=timezone.now() - timedelta(days=40))
        kinds = {t['kind'] for t in self.as_(self.admin).get('/api/v1/dashboard/?journal=all').json()['tasks']}
        self.assertIn('needs_reviewers', kinds)      # 1 reviewer < default 2
        self.assertIn('late_revisions', kinds)       # 40 days > default 30
        self.patch_({'reviewers_per_manuscript': 1, 'revision_days': 60})
        kinds = {t['kind'] for t in self.as_(self.admin).get('/api/v1/dashboard/?journal=all').json()['tasks']}
        self.assertNotIn('needs_reviewers', kinds)
        self.assertNotIn('late_revisions', kinds)

    def test_reviewer_applications_can_be_closed(self):
        self.patch_({'accept_reviewer_applications': False})
        self.assertFalse(self.client.get('/api/v1/reviewer-apply/').json()['open'])
        r = self.client.post('/api/v1/reviewer-apply/', {'first_name': 'A', 'last_name': 'B', 'email': 'a@b.ng'})
        self.assertEqual(r.status_code, 403)

    def test_maintenance_mode(self):
        self.patch_({'maintenance_mode': True})
        self.client.logout()
        self.assertEqual(self.client.get('/').status_code, 503)
        self.assertNotEqual(self.client.get('/login/').status_code, 503)
        self.client.force_login(self.chief_a)
        self.assertNotEqual(self.client.get('/').status_code, 503)
        self.client.force_login(self.author)
        self.assertEqual(self.client.get('/').status_code, 503)

    def test_fee(self):
        r = self.as_(self.admin).put(f'/api/v1/settings/fees/{self.ja.pk}/', {'amount': '25,000', 'is_active': True},
                                     content_type='application/json')
        self.assertEqual(r.status_code, 200, r.content)
        fee = JournalFee.objects.get(journal=self.ja)
        self.assertEqual((fee.amount, fee.is_active), (25000, True))
        r = self.as_(self.admin).put(f'/api/v1/settings/fees/{self.ja.pk}/', {'amount': 'abc'}, content_type='application/json')
        self.assertEqual(r.status_code, 400)

    def test_sender_name(self):
        from .utils import get_from_email
        self.patch_({'email_sender_name': 'JJEL Office'})
        self.assertTrue(get_from_email().startswith('JJEL Office <'))

    def test_test_email_and_csv(self):
        self.assertEqual(self.as_(self.admin).post('/api/v1/settings/test-email/').status_code, 200)
        self.assertEqual(mail.outbox[-1].to, [self.admin.email])
        Article.objects.create(title='Café, Tones', journal=self.ja, author=self.author, status='published')
        r = self.as_(self.admin).get('/api/v1/export/articles.csv')
        self.assertEqual(r.status_code, 200)
        body = r.content.decode('utf-8-sig')
        self.assertIn('"Café, Tones"', body)
        self.assertEqual(self.as_(self.chief_a).get('/api/v1/export/articles.csv').status_code, 403)

    def test_scholar_tags_on_published_article(self):
        art = Article.objects.create(title='Indexed', journal=self.ja, author=self.author, status='published',
                                     published_at=timezone.now())
        ArticleAuthor.objects.create(article=art, name='Ada Eze', affiliation='UniJos')
        r = self.client.get(f'/articles/{art.pk}/')
        self.assertContains(r, '<meta name="citation_title" content="Indexed">')
        self.assertContains(r, '<meta name="citation_author" content="Ada Eze">')


# ---------------------------------------------------------------- submissions

from .models import DocumentVersion, JournalFee  # noqa: E402,F811


class SubmissionWorkflowTests(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.sub = Submission.objects.create(author=self.author, journal=self.ja, title='Tone in Hausa',
                                             document=SimpleUploadedFile('m.docx', b'x'))
        self.guest = GuestReviewer.objects.create(email='g@t.ng', first_name='Gus', last_name='Guest')
        self.base = f'/api/v1/submissions/{self.sub.pk}/'

    def post(self, path, data=None, user=None):
        return self.as_(user or self.chief_a).post(self.base + path, data or {}, content_type='application/json')

    def upload_copy(self):
        return self.as_(self.chief_a).post(self.base + 'review-copy/', {
            'document': SimpleUploadedFile('copy.docx', b'x')})

    def test_list_scoped_and_counted(self):
        Submission.objects.create(author=self.author, journal=self.jb, title='Other', document=SimpleUploadedFile('m.docx', b'x'))
        data = self.as_(self.chief_a).get('/api/v1/submissions/').json()
        self.assertEqual([r['id'] for r in data['results']], [self.sub.pk])
        self.assertEqual(data['counts']['new'], 1)
        self.assertEqual(self.as_(self.managing_a).get('/api/v1/submissions/').status_code, 403)
        self.assertEqual(self.as_(self.chief_a).get(f'/api/v1/submissions/?q=hausa').json()['total'], 1)

    def test_other_journal_forbidden(self):
        other = Submission.objects.create(author=self.author, journal=self.jb, title='O', document=SimpleUploadedFile('m.docx', b'x'))
        self.assertEqual(self.as_(self.chief_a).get(f'/api/v1/submissions/{other.pk}/').status_code, 403)

    def test_assign_requires_review_copy(self):
        r = self.post('reviewers/', {'reviewer': f'guest-{self.guest.pk}'})
        self.assertEqual(r.status_code, 400)
        r = self.upload_copy()
        self.assertEqual(r.status_code, 201, r.content)
        self.sub.refresh_from_db()
        self.assertEqual(self.sub.status, 'preparing')
        self.assertTrue(r.json()['actions']['assign'])

    def test_assign_guest_sends_link_and_starts_review(self):
        self.upload_copy()
        mail.outbox.clear()
        r = self.post('reviewers/', {'reviewer': f'guest-{self.guest.pk}', 'notes': 'Focus on §3'})
        self.assertEqual(r.status_code, 201, r.content)
        a = Assignment.objects.get(submission=self.sub)
        self.assertTrue(a.access_token)
        self.assertEqual(mail.outbox[-1].to, ['g@t.ng'])
        self.assertIn(a.access_token, mail.outbox[-1].body)
        self.assertIn('Focus on §3', mail.outbox[-1].body)
        self.sub.refresh_from_db()
        self.assertEqual(self.sub.status, 'in_review')
        # no double assignment
        self.assertEqual(self.post('reviewers/', {'reviewer': f'guest-{self.guest.pk}'}).status_code, 400)

    def test_assign_user_checks_author_and_capacity(self):
        self.upload_copy()
        self.assertEqual(self.post('reviewers/', {'reviewer': f'user-{self.author.pk}'}).status_code, 400)
        SiteSettings.load(); SiteSettings.objects.update(max_active_reviews=1)
        other = Submission.objects.create(author=self.author, journal=self.ja, title='O', document=SimpleUploadedFile('m.docx', b'x'))
        Assignment.objects.create(submission=other, assigned_to=self.reviewer_a, role='reviewer', assigned_by=self.admin)
        r = self.post('reviewers/', {'reviewer': f'user-{self.reviewer_a.pk}'})
        self.assertEqual(r.status_code, 400)
        self.assertEqual(r.json()['code'][0] if isinstance(r.json()['code'], list) else r.json()['code'], 'at_capacity')
        r = self.post('reviewers/', {'reviewer': f'user-{self.reviewer_a.pk}', 'override': True})
        self.assertEqual(r.status_code, 201, r.content)
        self.assertIn('/assignments/', mail.outbox[-1].body)

    def test_options_ranked(self):
        self.guest.journals.add(self.ja)
        rows = self.as_(self.chief_a).get(self.base + 'reviewer-options/').json()
        self.assertTrue(rows[0]['for_journal'])

    def test_withdraw_and_remind(self):
        self.upload_copy()
        self.post('reviewers/', {'reviewer': f'guest-{self.guest.pk}'})
        a = Assignment.objects.get(submission=self.sub)
        r = self.as_(self.chief_a).post(f'/api/v1/assignments/{a.pk}/remind/')
        self.assertEqual(r.status_code, 200, r.content)
        self.assertIn('Reminder', mail.outbox[-1].subject)
        self.assertEqual(self.as_(self.chief_a).post(f'/api/v1/assignments/{a.pk}/withdraw/').status_code, 200)
        a.refresh_from_db()
        self.assertEqual(a.status, 'declined')

    def _with_review(self):
        self.upload_copy()
        self.post('reviewers/', {'reviewer': f'guest-{self.guest.pk}'})
        Assignment.objects.filter(submission=self.sub).update(
            status='completed', completed_at=timezone.now(), recommendation='minor_revision', feedback='Tighten §2')

    def test_decisions(self):
        self._with_review()
        d = self.as_(self.chief_a).get(self.base).json()
        self.assertEqual(d['status_label'], 'Reviews in')
        # associate editors can request revisions but not accept
        self.assertEqual(self.post('decision/', {'decision': 'accept'}, user=self.associate_a).status_code, 403)
        self.assertEqual(self.post('decision/', {'decision': 'revise'}).status_code, 400)  # notes required
        r = self.post('decision/', {'decision': 'revise', 'notes': 'Fix the tables'}, user=self.associate_a)
        self.assertEqual(r.status_code, 200, r.content)
        self.assertIn('Fix the tables', mail.outbox[-1].body)
        self.sub.refresh_from_db()
        self.assertEqual(self.sub.status, 'revision_requested')

    def test_share_reviews(self):
        self._with_review()
        r = self.post('share-reviews/')
        self.assertEqual(r.status_code, 200, r.content)
        self.assertIn('Tighten §2', mail.outbox[-1].body)
        self.assertNotIn('Gus', mail.outbox[-1].body)  # reviewer stays anonymous

    def test_new_round(self):
        self._with_review()
        Submission.objects.filter(pk=self.sub.pk).update(status='revised')
        r = self.post('decision/', {'decision': 'new_round'})
        self.assertEqual(r.json()['submission']['round'], 2)

    def test_accept_production_and_publish(self):
        self._with_review()
        self.assertEqual(self.post('decision/', {'decision': 'accept'}).status_code, 200)
        issue = self.issue()
        self.assertEqual(self.post('production/', {'issue': self.issue(journal=self.jb).pk}).status_code, 400)
        r = self.post('production/', {'issue': issue.pk})
        self.assertEqual(r.status_code, 200, r.content)
        art = Article.objects.get(pk=r.json()['article_id'])
        self.assertEqual((art.issue_id, art.status, art.title), (issue.pk, 'accepted', 'Tone in Hausa'))
        self.assertTrue(art.authors.filter(is_corresponding=True, email='author@t.ng').exists())
        self.assertEqual(r.json()['submission']['status_label'], 'In production')
        art.file = SimpleUploadedFile('a.pdf', b'%PDF-1.4'); art.save()
        self.assertEqual(self.as_(self.chief_a).post(f'/api/v1/issues/{issue.pk}/publish/').status_code, 200)
        self.sub.refresh_from_db()
        self.assertEqual(self.sub.status, 'published')

    def test_fee_gates_production_and_can_be_waived(self):
        JournalFee.objects.create(journal=self.ja, amount=25000, is_active=True)
        Submission.objects.filter(pk=self.sub.pk).update(status='approved')
        r = self.post('production/', {'issue': self.issue().pk})
        self.assertTrue(r.json()['awaiting_payment'])
        self.sub.refresh_from_db()
        self.assertEqual(self.sub.status, 'awaiting_payment')
        self.assertEqual(self.post('waive-fee/', {}).status_code, 400)
        r = self.post('waive-fee/', {'reason': 'Departmental staff'})
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(r.json()['status'], 'approved')
        self.assertTrue(r.json()['actions']['send_to_production'])

    def test_reject_withdraws_active_reviews(self):
        self.upload_copy()
        self.post('reviewers/', {'reviewer': f'guest-{self.guest.pk}'})
        r = self.post('decision/', {'decision': 'reject', 'notes': 'Out of scope'})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(Assignment.objects.get(submission=self.sub).status, 'declined')


class ArticleListTests(ApiTestCase):
    def test_list_filters_and_scope(self):
        issue = self.issue()
        ready = self.article(issue)
        missing = self.article(issue, with_pdf=False)
        missing.title = 'Tonal Hausa'; missing.save()
        loose = Article.objects.create(title='Old one', abstract='', content='', author=self.author,
                                       journal=self.ja, status='published')
        Article.objects.create(title='Elsewhere', abstract='', content='', author=self.author, journal=self.jb)
        ArticleMetric.objects.create(article=ready, kind='view', date=timezone.localdate(), count=4)
        r = self.as_(self.managing_a).get('/api/v1/articles/').json()
        self.assertEqual(r['total'], 3)
        self.assertEqual(r['counts']['missing_pdf'], 1)
        self.assertEqual(r['counts']['no_issue'], 1)
        self.assertEqual(next(x for x in r['results'] if x['id'] == ready.pk)['views'], 4)
        # author-name search must not multiply metrics
        r = self.as_(self.managing_a).get('/api/v1/articles/?q=ada').json()
        self.assertEqual(next(x for x in r['results'] if x['id'] == ready.pk)['views'], 4)
        self.assertEqual([x['id'] for x in self.as_(self.managing_a).get('/api/v1/articles/?q=tonal').json()['results']], [missing.pk])
        self.assertEqual([x['id'] for x in self.as_(self.managing_a).get('/api/v1/articles/?status=no_issue').json()['results']], [loose.pk])
        self.assertEqual(self.as_(self.associate_a).get('/api/v1/articles/').status_code, 403)

    def test_issueless_article_can_be_placed(self):
        loose = Article.objects.create(title='Old one', abstract='A', content='', author=self.author,
                                       journal=self.ja, status='published')
        ArticleAuthor.objects.create(article=loose, name='Ada Eze')
        issue = self.issue(is_published=True)
        r = self.as_(self.managing_a).patch(f'/api/v1/articles/{loose.pk}/', {'issue': issue.pk}, content_type='application/json')
        self.assertEqual(r.status_code, 200, r.content)
        loose.refresh_from_db()
        self.assertEqual(loose.issue_id, issue.pk)


from .models import SubmissionMessage  # noqa: E402


class MessageThreadTests(ApiTestCase):
    """Private threads: editors ↔ author, editors ↔ each reviewer."""

    def setUp(self):
        super().setUp()
        self.sub = Submission.objects.create(author=self.author, journal=self.ja, title='Tone in Hausa',
                                             document=SimpleUploadedFile('m.docx', b'x'))
        self.rev = User.objects.create_user(email='rev@t.ng', password='x', first_name='Rita', last_name='Reviewer')
        self.guest = GuestReviewer.objects.create(email='g@t.ng', first_name='Gus', last_name='Guest')
        self.a_user = Assignment.objects.create(submission=self.sub, assigned_to=self.rev, assigned_by=self.chief_a,
                                                role='reviewer', status='active')
        self.a_guest = Assignment.objects.create(submission=self.sub, guest_reviewer=self.guest, assigned_by=self.chief_a,
                                                 role='reviewer', status='active', access_token='tok123')
        self.base = f'/api/v1/submissions/{self.sub.pk}/threads/'

    def test_editor_sees_threads_and_party_gets_email(self):
        keys = [t['key'] for t in self.as_(self.chief_a).get(self.base).json()]
        self.assertEqual(keys, ['author', f'user-{self.rev.pk}', f'guest-{self.guest.pk}', 'office'])
        mail.outbox.clear()
        r = self.as_(self.chief_a).post(self.base + f'user-{self.rev.pk}/', {'content': 'Any update?'})
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual(mail.outbox[-1].to, ['rev@t.ng'])
        self.assertIn('Any update?', mail.outbox[-1].body)
        self.assertEqual(r.json()[0]['sender'], email_registry.person(self.chief_a))

    def test_office_notes_email_nobody(self):
        mail.outbox.clear()
        self.as_(self.chief_a).post(self.base + 'office/', {'content': 'Internal'})
        self.assertEqual(len(mail.outbox), 0)

    def test_unknown_thread_and_other_editors_rejected(self):
        self.assertEqual(self.as_(self.chief_a).get(self.base + 'user-99999/').status_code, 400)
        self.assertEqual(self.as_(self.managing_a).get(self.base).status_code, 403)
        chief_b = self._user('chief.b@t.ng', self.jb, JournalRole.ROLE_CHIEF_EDITOR)
        self.assertEqual(self.as_(chief_b).get(self.base).status_code, 403)

    def test_reviewer_only_sees_own_thread_and_editors_stay_anonymous(self):
        self.as_(self.chief_a).post(self.base + 'author/', {'content': 'For the author'})
        self.as_(self.chief_a).post(self.base + f'guest-{self.guest.pk}/', {'content': 'For the guest'})
        self.as_(self.chief_a).post(self.base + f'user-{self.rev.pk}/', {'content': 'For Rita'})
        r = self.as_(self.rev).get(f'/api/v1/account/reviews/{self.sub.pk}/').json()['messages']
        self.assertEqual([m['content'] for m in r], ['For Rita'])
        self.assertEqual(r[0]['sender'], 'Editorial office')
        g = self.client.get(f'/api/v1/guest/review/{self.sub.pk}/tok123/').json()['messages']
        self.assertEqual([m['content'] for m in g], ['For the guest'])

    def test_reviewer_reply_goes_to_editors_named_by_number(self):
        mail.outbox.clear()
        r = self.as_(self.rev).post(f'/api/v1/account/reviews/{self.sub.pk}/messages/', {'content': 'Tables missing'})
        self.assertEqual(r.status_code, 201)
        m = SubmissionMessage.objects.get()
        self.assertEqual((m.thread, m.from_editor), (f'user-{self.rev.pk}', False))
        self.assertIn('chief.a@t.ng', mail.outbox[-1].to)
        self.assertIn('Reviewer 1', mail.outbox[-1].subject)
        # editors read it, which marks it read and clears the unread badge
        t = next(t for t in self.as_(self.chief_a).get(self.base).json() if t['key'] == f'user-{self.rev.pk}')
        self.assertEqual(t['unread'], 1)
        self.as_(self.chief_a).get(self.base + f'user-{self.rev.pk}/')
        self.assertTrue(SubmissionMessage.objects.get().is_read)

    def test_author_thread_and_outsider_blocked(self):
        url = f'/api/v1/account/submissions/{self.sub.pk}/messages/'
        self.as_(self.author).post(url, {'content': 'Question'})
        self.assertEqual(SubmissionMessage.objects.get().thread, 'author')
        self.assertEqual([m['content'] for m in self.as_(self.author).get(url).json()], ['Question'])
        stranger = User.objects.create_user(email='s@t.ng', password='x')
        self.assertEqual(self.as_(stranger).post(url, {'content': 'Hi'}).status_code, 404)
        # a reviewer can't reach the author's thread either
        self.assertEqual(self.as_(self.rev).get(url).status_code, 404)

    def test_guest_posts_from_review_link(self):
        r = self.client.post(f'/api/v1/guest/review/{self.sub.pk}/tok123/messages/', {'content': 'From guest'})
        self.assertEqual(r.status_code, 201)
        m = SubmissionMessage.objects.get()
        self.assertEqual((m.thread, m.guest_sender_id, m.sender_id), (f'guest-{self.guest.pk}', self.guest.pk, None))
        self.assertEqual(self.client.post(f'/api/v1/guest/review/{self.sub.pk}/wrong/messages/', {'content': 'x'}).status_code, 404)

    def test_unread_count_only_own_threads(self):
        self.as_(self.chief_a).post(self.base + f'user-{self.rev.pk}/', {'content': 'a'})
        self.as_(self.chief_a).post(self.base + 'author/', {'content': 'b'})
        rows = self.as_(self.rev).get('/api/v1/account/reviews/').json()
        self.assertEqual(rows[0]['unread_messages'], 1)                  # only Rita's own thread
        self.assertEqual(self.as_(self.author).get('/api/v1/account/submissions/').json()[0]['unread_messages'], 1)
        self.as_(self.rev).get(f'/api/v1/account/reviews/{self.sub.pk}/')   # reading clears it
        self.assertEqual(self.as_(self.rev).get('/api/v1/account/reviews/').json()[0]['unread_messages'], 0)

    def test_threads_stay_open_after_review_submitted(self):
        Assignment.objects.filter(pk__in=[self.a_user.pk, self.a_guest.pk]).update(status='completed', completed_at=timezone.now())
        mail.outbox.clear()
        self.as_(self.chief_a).post(self.base + f'guest-{self.guest.pk}/', {'content': 'One question'})
        self.assertIn(f'/guest-review/{self.sub.pk}/tok123/', mail.outbox[-1].body)
        g = self.client.get(f'/api/v1/guest/review/{self.sub.pk}/tok123/').json()
        self.assertEqual((g['status'], g['messages'][0]['content']), ('completed', 'One question'))
        r = self.client.post(f'/api/v1/guest/review/{self.sub.pk}/tok123/messages/', {'content': 'Answer'})
        self.assertEqual(r.status_code, 201)
        mine = self.as_(self.rev).get(f'/api/v1/account/reviews/{self.sub.pk}/').json()
        self.assertEqual(mine['status'], 'completed')
        # a finished review can't be sent again
        again = self.as_(self.rev).post(f'/api/v1/account/reviews/{self.sub.pk}/', {'recommendation': 'reject', 'feedback': 'x' * 60})
        self.assertEqual(again.status_code, 400)


class PublicSiteTests(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.iss = self.issue(is_published=True)
        self.art = self.article(self.iss, status='published')
        self.art.title = 'Tone in Hausa'
        self.art.abstract = '<p>Study <script>alert(1)</script><a href="javascript:x()" onclick="y()">link</a></p>'
        self.art.doi = '10.1/x'
        self.art.save()

    def test_article_shell_has_scholar_tags_and_crawler_copy(self):
        r = self.client.get(f'/articles/{self.art.pk}/')
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, '<meta name="citation_title" content="Tone in Hausa">', html=False)
        self.assertContains(r, '<meta name="citation_author" content="Ada Eze">', html=False)
        self.assertContains(r, 'citation_pdf_url')
        self.assertContains(r, '<title>Tone in Hausa · ')
        self.assertContains(r, '<h1>Tone in Hausa</h1>')       # plain copy inside #root
        self.assertContains(r, 'app/site.js')
        self.assertNotContains(r, '<script>alert(1)')
        self.assertNotContains(r, 'javascript:')

    def test_api_sanitises_rich_text_and_hides_editorial_history(self):
        d = self.client.get(f'/api/v1/public/articles/{self.art.pk}/').json()
        self.assertNotIn('<script>', d['abstract_html'])
        self.assertNotIn('onclick', d['abstract_html'])
        self.assertNotIn('javascript:', d['abstract_html'])
        self.assertNotIn('logs', d)
        self.assertIn('doi.org/10.1/x', d['citation'])

    def test_unpublished_articles_are_not_public(self):
        draft = self.article(self.iss, status='accepted')
        self.assertEqual(self.client.get(f'/articles/{draft.pk}/').status_code, 404)
        self.assertEqual(self.client.get(f'/api/v1/public/articles/{draft.pk}/').status_code, 404)
        ids = [a['id'] for a in self.client.get('/api/v1/public/search/').json()['results']]
        self.assertEqual(ids, [self.art.pk])

    def test_inactive_journal_hidden(self):
        self.ja.is_active = False
        self.ja.save()
        self.assertEqual(self.client.get(f'/journals/{self.ja.slug}/').status_code, 404)
        self.assertEqual(self.client.get(f'/api/v1/public/articles/{self.art.pk}/').status_code, 404)

    def test_search_filters(self):
        api = '/api/v1/public/search/'
        self.assertEqual(self.client.get(api + '?q=hausa').json()['total'], 1)
        self.assertEqual(self.client.get(api + '?q=ada+eze').json()['total'], 1)
        self.assertEqual(self.client.get(api + '?q=nothing').json()['total'], 0)
        self.assertEqual(self.client.get(api + f'?journal={self.jb.slug}').json()['total'], 0)

    def test_site_info_shows_signed_in_state(self):
        self.assertIsNone(self.client.get('/api/v1/public/site/').json()['user'])
        u = self.as_(self.chief_a).get('/api/v1/public/site/').json()['user']
        self.assertTrue(u['is_staff'])
        self.assertFalse(self.as_(self.author).get('/api/v1/public/site/').json()['user']['is_staff'])

    def test_every_public_page_serves_the_site_bundle(self):
        for url in ['/', '/journals/', f'/journals/{self.ja.slug}/', f'/journals/{self.ja.slug}/issues/',
                    f'/journals/{self.ja.slug}/issues/{self.iss.pk}/', f'/journals/{self.ja.slug}/editorial-board/',
                    '/articles/', '/articles/search/', '/archives/']:
            r = self.client.get(url)
            self.assertEqual(r.status_code, 200, url)
            self.assertContains(r, 'app/site.js', msg_prefix=url)

    def test_missing_page_is_a_real_404_drawn_by_the_site(self):
        r = self.client.get('/articles/99999/')
        self.assertEqual(r.status_code, 404)
        self.assertContains(r, 'app/site.js', status_code=404)
        self.assertContains(r, 'noindex', status_code=404)


class AccountTests(ApiTestCase):
    """Sign-in, author and reviewer APIs behind the React account pages."""

    def setUp(self):
        super().setUp()
        self.author.set_password('Str0ng-pass!')
        self.author.first_name = 'Ada'
        self.author.save()
        self.sub = Submission.objects.create(author=self.author, journal=self.ja, title='Tone in Hausa',
                                             document=SimpleUploadedFile('m.docx', b'x'))

    # ------------------------------------------------------------- sign in
    def test_login_and_safe_next(self):
        c = self.client
        bad = c.post('/api/v1/auth/login/', {'email': 'author@t.ng', 'password': 'nope'}, content_type='application/json')
        self.assertEqual(bad.status_code, 400)
        r = c.post('/api/v1/auth/login/', {'email': 'author@t.ng', 'password': 'Str0ng-pass!', 'next': 'https://evil.example/'},
                   content_type='application/json')
        self.assertEqual(r.json()['redirect'], '/dashboard/')            # never off-site
        c.logout()
        r = c.post('/api/v1/auth/login/', {'email': 'author@t.ng', 'password': 'Str0ng-pass!', 'next': '/submissions/new/'},
                   content_type='application/json')
        self.assertEqual(r.json()['redirect'], '/submissions/new/')
        self.assertEqual(self.as_(self.chief_a).post('/api/v1/auth/login/', {}, content_type='application/json').status_code, 400)

    def test_login_requires_csrf_token(self):
        from django.test import Client
        c = Client(enforce_csrf_checks=True)
        r = c.post('/api/v1/auth/login/', {'email': 'author@t.ng', 'password': 'Str0ng-pass!'}, content_type='application/json')
        self.assertEqual(r.status_code, 403)
        c.get('/login/')                                             # sets the cookie
        r = c.post('/api/v1/auth/login/', {'email': 'author@t.ng', 'password': 'Str0ng-pass!'},
                   content_type='application/json', HTTP_X_CSRFTOKEN=c.cookies['csrftoken'].value)
        self.assertEqual(r.status_code, 200)

    def test_register_signs_in_and_welcomes(self):
        mail.outbox.clear()
        r = self.client.post('/api/v1/auth/register/', {'first_name': 'Bo', 'last_name': 'Ade', 'email': 'bo@t.ng',
                                                        'password': 'Another-g00d-one'}, content_type='application/json')
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual(self.client.get('/api/v1/public/site/').json()['user']['email'], 'bo@t.ng')
        self.assertEqual(mail.outbox[-1].to, ['bo@t.ng'])
        weak = self.client.post('/api/v1/auth/register/', {'first_name': 'C', 'last_name': 'D', 'email': 'c@t.ng',
                                                           'password': '123'}, content_type='application/json')
        self.assertIn('password', weak.json())

    def test_password_reset_round_trip(self):
        import re
        mail.outbox.clear()
        r = self.client.post('/api/v1/auth/password-reset/', {'email': 'author@t.ng'}, content_type='application/json')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.client.post('/api/v1/auth/password-reset/', {'email': 'nobody@t.ng'},
                                          content_type='application/json').status_code, 200)   # no probing
        self.assertEqual(len(mail.outbox), 1)
        link = re.search(r'/password-reset-confirm/([^/]+)/([^/\s"]+)/', mail.outbox[0].body)
        uid, token = link.groups()
        api = f'/api/v1/auth/password-reset/{uid}/{token}/'
        self.assertTrue(self.client.get(api).json()['valid'])
        self.assertEqual(self.client.get(f'/password-reset-confirm/{uid}/{token}/').status_code, 200)
        r = self.client.post(api, {'password': 'Brand-new-pass-9'}, content_type='application/json')
        self.assertEqual(r.status_code, 200, r.content)
        self.author.refresh_from_db()
        self.assertTrue(self.author.check_password('Brand-new-pass-9'))
        self.assertFalse(self.client.get(api).json()['valid'])           # one use only

    def test_pages_need_sign_in_and_editors_go_to_console(self):
        r = self.client.get(f'/submissions/{self.sub.pk}/')
        self.assertEqual(r.status_code, 302)
        self.assertIn('/login/?next=', r['Location'])
        self.assertEqual(self.as_(self.author).get(f'/submissions/{self.sub.pk}/').status_code, 200)
        r = self.as_(self.chief_a).get(f'/submissions/{self.sub.pk}/')
        self.assertRedirects(r, f'/console/submissions/{self.sub.pk}', fetch_redirect_response=False)
        self.assertRedirects(self.as_(self.chief_a).get('/dashboard/'), '/console/', fetch_redirect_response=False)
        self.assertEqual(self.as_(self.author).get('/login/').status_code, 302)   # already signed in

    def test_profile_update(self):
        r = self.as_(self.author).patch('/api/v1/account/profile/', {'first_name': 'Adaeze', 'affiliation': 'UniJos'},
                                        content_type='application/json')
        self.assertEqual(r.json()['first_name'], 'Adaeze')
        clash = self.as_(self.author).patch('/api/v1/account/profile/', {'email': 'chief.a@t.ng'}, content_type='application/json')
        self.assertEqual(clash.status_code, 400)

    # -------------------------------------------------------------- authors
    def _review(self, **kw):
        return Assignment.objects.create(submission=self.sub, assigned_to=self.reviewer_a, assigned_by=self.chief_a,
                                         role='reviewer', **kw)

    def test_reviews_hidden_from_author_until_shared_or_decided(self):
        self._review(status='completed', recommendation='minor_revision', feedback='Good but fix §2.',
                     completed_at=timezone.now(), amended_document=SimpleUploadedFile('notes.pdf', b'%PDF'))
        url = f'/api/v1/account/submissions/{self.sub.pk}/'
        self.sub.status = 'with_editor'; self.sub.save()
        self.assertIsNone(self.as_(self.author).get(url).json()['reviews'])
        self.sub.status = 'revision_requested'; self.sub.save()
        reviews = self.as_(self.author).get(url).json()['reviews']
        self.assertEqual(reviews[0]['feedback'], '<p>Good but fix §2.</p>')   # old plain text arrives as a paragraph
        self.assertNotIn('rev.a', str(reviews))                       # reviewer never named
        dl = self.as_(self.author).get(reviews[0]['annotated_url'])
        self.assertEqual(dl.status_code, 200)
        self.assertNotIn('notes', dl['Content-Disposition'])           # file renamed too

    def test_revision_upload_notifies_editors(self):
        SubmissionLog.objects.create(submission=self.sub, user=self.chief_a, action='Revision requested',
                                     details={'notes': 'Shorten the intro'})
        self.sub.status = 'revision_requested'; self.sub.save()
        d = self.as_(self.author).get(f'/api/v1/account/submissions/{self.sub.pk}/').json()
        self.assertEqual(d['revision']['notes'], 'Shorten the intro')
        mail.outbox.clear()
        r = self.as_(self.author).post(f'/api/v1/account/submissions/{self.sub.pk}/revise/',
                                       {'document': SimpleUploadedFile('v2.docx', b'y'), 'notes': 'Done'})
        self.assertEqual(r.status_code, 200, r.content)
        self.sub.refresh_from_db()
        self.assertEqual(self.sub.status, 'revised')
        self.assertIn('chief.a@t.ng', mail.outbox[-1].to)
        self.assertIn('Revised manuscript', mail.outbox[-1].subject)
        again = self.as_(self.author).post(f'/api/v1/account/submissions/{self.sub.pk}/revise/',
                                           {'document': SimpleUploadedFile('v3.docx', b'z')})
        self.assertEqual(again.status_code, 400)

    def test_authors_only_see_their_own(self):
        other = User.objects.create_user('o@t.ng', 'pw')
        self.assertEqual(self.as_(other).get(f'/api/v1/account/submissions/{self.sub.pk}/').status_code, 404)
        self.assertEqual(self.as_(other).get('/api/v1/account/submissions/').json(), [])

    # ------------------------------------------------------------ reviewers
    def test_reviewer_submits_review_and_editors_hear(self):
        self._review(status='active')
        url = f'/api/v1/account/reviews/{self.sub.pk}/'
        d = self.as_(self.reviewer_a).get(url).json()
        self.assertEqual(d['status'], 'active')
        self.assertNotIn('author@t.ng', str(d))
        short = self.as_(self.reviewer_a).post(url, {'recommendation': 'reject', 'feedback': 'Too short'})
        self.assertEqual(short.status_code, 400)
        mail.outbox.clear()
        r = self.as_(self.reviewer_a).post(url, {'recommendation': 'major_revision', 'feedback': 'Solid idea. ' * 10,
                                                 'annotated': SimpleUploadedFile('a.docx', b'x')})
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(r.json()['status'], 'completed')
        self.assertIn('chief.a@t.ng', mail.outbox[-1].to)
        self.assertEqual(self.as_(self.author).get(url).status_code, 404)    # not the author's to see

    def test_guest_review_flow(self):
        g = GuestReviewer.objects.create(email='g@t.ng', first_name='Gus', last_name='Guest')
        Assignment.objects.create(submission=self.sub, guest_reviewer=g, assigned_by=self.chief_a, role='reviewer',
                                  status='active', access_token='tok9')
        home = self.client.get(f'/api/v1/guest/{g.invitation_token}/').json()
        self.assertEqual(home['assignments'][0]['url'], f'/guest-review/{self.sub.pk}/tok9/')
        self.assertEqual(self.client.get(f'/guest-review/{self.sub.pk}/tok9/').status_code, 200)
        mail.outbox.clear()
        r = self.client.post(f'/api/v1/guest/review/{self.sub.pk}/tok9/', {'recommendation': 'approve', 'feedback': 'Lovely work. ' * 6})
        self.assertEqual(r.status_code, 200, r.content)
        to = [a for m in mail.outbox for a in m.to]
        self.assertIn('g@t.ng', to)                    # thank-you
        self.assertIn('chief.a@t.ng', to)              # editors told
        self.assertEqual(self.client.get(f'/api/v1/guest/review/{self.sub.pk}/bad/').status_code, 404)


class JournalContentTests(ApiTestCase):
    """Console screens that replaced /manage/journals/<pk>/... and /management/hero-slides/."""

    def png(self, name='i.png'):
        from io import BytesIO
        from PIL import Image
        buf = BytesIO(); Image.new('RGB', (4, 4)).save(buf, 'PNG')
        return SimpleUploadedFile(name, buf.getvalue(), content_type='image/png')

    def test_policy_pages_slug_and_public_site(self):
        url = f'/api/v1/journals/{self.ja.pk}/pages/'
        r = self.as_(self.chief_a).post(url, {'title': 'Peer Review Policy', 'content': '<p>Double blind.</p><script>x</script>'},
                                        content_type='application/json')
        self.assertEqual(r.status_code, 201, r.content)
        page = r.json()[0]
        self.assertEqual(page['slug'], 'peer-review-policy')
        self.assertNotIn('<script', page['content'])
        dup = self.as_(self.chief_a).post(url, {'title': 'Peer review policy', 'content': 'x'}, content_type='application/json')
        self.assertIn('slug', dup.json())
        self.assertEqual(self.client.get('/api/v1/public/journals/ja/pages/peer-review-policy/').status_code, 200)
        self.as_(self.chief_a).patch(f'/api/v1/journal-pages/{page["id"]}/', {'is_published': False}, content_type='application/json')
        self.assertEqual(self.client.get('/api/v1/public/journals/ja/pages/peer-review-policy/').status_code, 404)
        self.assertEqual(self.as_(self.associate_a).post(url, {'title': 'X', 'content': 'x'}, content_type='application/json').status_code, 403)

    def test_logo_upload_and_remove(self):
        url = f'/api/v1/journals/{self.ja.pk}/content/'
        r = self.as_(self.chief_a).patch(url, encode_multipart(BOUNDARY, {'logo': self.png()}), content_type=MULTIPART_CONTENT)
        self.assertTrue(r.json()['logo'])
        bad = SimpleUploadedFile('x.exe', b'MZ', content_type='application/octet-stream')
        self.assertEqual(self.as_(self.chief_a).patch(url, encode_multipart(BOUNDARY, {'cover_image': bad}),
                                                      content_type=MULTIPART_CONTENT).status_code, 400)
        r = self.as_(self.chief_a).patch(url, {'remove_logo': True}, content_type='application/json')
        self.assertIsNone(r.json()['logo'])

    def test_hero_slides_are_site_admin_only(self):
        self.assertEqual(self.as_(self.chief_a).get('/api/v1/hero-slides/').status_code, 403)
        r = self.as_(self.admin).post('/api/v1/hero-slides/', {'title': 'Welcome', 'image': self.png(), 'button_url': 'javascript:x'})
        self.assertIn('button_url', r.json())
        r = self.as_(self.admin).post('/api/v1/hero-slides/', {'title': 'Welcome', 'image': self.png(), 'button_url': '/journals/'})
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual([s['title'] for s in self.client.get('/api/v1/public/home/').json()['slides']], ['Welcome'])
        sid = r.json()[0]['id']
        self.as_(self.admin).patch(f'/api/v1/hero-slides/{sid}/', encode_multipart(BOUNDARY, {'is_active': 'false'}),
                                   content_type=MULTIPART_CONTENT)
        self.assertEqual(self.client.get('/api/v1/public/home/').json()['slides'], [])


class RichTextTests(ApiTestCase):
    """Rich-text fields: cleaned to the editor's allowlist, plain text where HTML can't go."""

    def test_sanitizer(self):
        from .sanitize import clean_html, plain_paragraphs, text_length
        self.assertEqual(clean_html('<p onclick="x()">Hi <script>alert(1)</script><b>there</b></p>'), '<p>Hi <strong>there</strong></p>')
        self.assertEqual(clean_html('<a href="javascript:alert(1)">x</a> <a href="//evil.example">y</a>'), '<p>x y</p>')
        self.assertIn('rel="nofollow noopener noreferrer"', clean_html('<a href="https://doi.org/10.1/x">doi</a>'))
        self.assertEqual(clean_html('<div><span style="color:red">Word</span></div><p><br></p><img src=x onerror=y>'), '<p>Word</p>')
        self.assertEqual(clean_html('H<sub>2</sub>O and E=mc<sup>2</sup>'), '<p>H<sub>2</sub>O and E=mc<sup>2</sup></p>')
        self.assertEqual(clean_html('Line one\n\nLine two'), '<p>Line one</p>\n\n<p>Line two</p>')
        self.assertEqual(clean_html('<p> </p><p><br></p>'), '')
        self.assertEqual(plain_paragraphs('<h3>Summary</h3><p>Fine &amp; clear.</p><ul><li>Fix §2</li></ul>'),
                         'Summary\nFine & clear.\n• Fix §2')
        self.assertEqual(text_length('<p><strong></strong>  ab </p>'), 2)
        self.assertEqual(plain_paragraphs('<ol start="3"><li>c</li><li>d</li></ol><ul><li>e</li></ul>'), '3. c\n4. d\n• e')

    def _sub(self):
        return Submission.objects.create(author=self.author, journal=self.ja, title='T',
                                         document=SimpleUploadedFile('m.docx', b'x'))

    def test_review_comments_need_real_text_and_are_cleaned(self):
        sub = self._sub()
        Assignment.objects.create(submission=sub, assigned_to=self.reviewer_a, assigned_by=self.chief_a,
                                  role='reviewer', status='active')
        url = f'/api/v1/account/reviews/{sub.pk}/'
        padded = '<p><strong>' + '&nbsp;' * 60 + '</strong></p><p>ok</p>'
        r = self.as_(self.reviewer_a).post(url, {'recommendation': 'reject', 'feedback': padded})
        self.assertIn('feedback', r.json())                       # tags and spaces don't count
        good = '<h3>Summary</h3><p>A careful study of <em>tone</em>.</p><ol><li>Expand §2 with more data.</li></ol><script>x</script>'
        r = self.as_(self.reviewer_a).post(url, {'recommendation': 'minor_revision', 'feedback': good})
        self.assertEqual(r.status_code, 200, r.content)
        a = Assignment.objects.get(submission=sub)
        self.assertNotIn('<script', a.feedback)
        self.assertIn('<em>tone</em>', a.feedback)
        # the email to the author carries plain text, not tags
        mail.outbox.clear()
        self.as_(self.chief_a).post(f'/api/v1/submissions/{sub.pk}/share-reviews/', {}, content_type='application/json')
        body = mail.outbox[-1].body
        self.assertIn('Summary\nA careful study of tone.', body)
        self.assertIn('1. Expand §2', body)
        self.assertNotIn('<em>', body)

    def test_cover_letter_is_cleaned_both_ways(self):
        r = self.as_(self.author).post('/api/v1/account/submissions/', {
            'journal': self.ja.pk, 'document': SimpleUploadedFile('p.docx', b'x'),
            'cover_letter': '<p>Dear editors, <a href="javascript:x">click</a> <u>new</u> data.</p><iframe src="//x"></iframe>'})
        self.assertEqual(r.status_code, 201, r.content)
        sub = Submission.objects.get(pk=r.json()['id'])
        self.assertEqual(sub.cover_letter, '<p>Dear editors, click <u>new</u> data.</p>')
        legacy = self._sub(); legacy.cover_letter = 'Plain old letter\n\nSecond para'; legacy.save()
        d = self.as_(self.chief_a).get(f'/api/v1/submissions/{legacy.pk}/').json()
        self.assertEqual(d['cover_letter'], '<p>Plain old letter</p>\n\n<p>Second para</p>')

    def test_abstract_required_and_rich(self):
        issue = self.issue()
        base = {'issue': issue.pk, 'title': 'Tone', 'authors': json.dumps([{'name': 'A. Author'}])}
        r = self.as_(self.chief_a).post('/api/v1/articles/', {**base, 'abstract': '<p><br></p>'})
        self.assertIn('abstract', r.json())
        r = self.as_(self.chief_a).post('/api/v1/articles/', {**base, 'abstract': '<p>On <em>Hausa</em> tone, H<sub>2</sub>.</p><p style="x">2nd</p>'})
        self.assertEqual(r.status_code, 201, r.content)
        art = Article.objects.get(pk=r.json()['id'])
        self.assertEqual(art.abstract, '<p>On <em>Hausa</em> tone, H<sub>2</sub>.</p><p>2nd</p>')

    def test_bio_and_issue_description_round_trip(self):
        r = self.as_(self.author).patch('/api/v1/account/profile/', {'bio': '<p>Lecturer, <strong>UniJos</strong><img src=x></p>'},
                                        content_type='application/json')
        self.assertEqual(r.json()['bio'], '<p>Lecturer, <strong>UniJos</strong></p>')
        issue = self.issue()
        r = self.as_(self.chief_a).patch(f'/api/v1/issues/{issue.pk}/', {'description': '<h2>Special issue</h2><p>On <em>orality</em></p>'},
                                         content_type='application/json')
        self.assertEqual(r.json()['description'], '<h2>Special issue</h2><p>On <em>orality</em></p>')
