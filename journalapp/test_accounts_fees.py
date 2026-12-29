"""Google sign-in, console vs. Django admin access, both author fees, and site pages."""
import base64
import json
import time
from unittest import mock
from urllib.parse import parse_qs, urlparse

from django.contrib.auth import get_user_model
from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings

from . import google_auth, paystack
from .models import Journal, JournalFee, JournalRole, Payment, SitePage, SiteSettings, Submission, SubmissionLog

User = get_user_model()
J = 'application/json'
KEYS = override_settings(PAYSTACK_SECRET_KEY='sk_test_dummy', PAYSTACK_PUBLIC_KEY='pk_test_dummy', PAYSTACK_CALLBACK_URL='')


class Base(TestCase):
    def setUp(self):
        self.owner = User.objects.create_superuser('owner@t.ng', 'pw')
        self.admin = User.objects.create_user('admin@t.ng', 'pw', is_staff=True)
        self.author = User.objects.create_user('author@t.ng', 'pw', first_name='Ada', last_name='Eze')
        self.chief = User.objects.create_user('chief@t.ng', 'pw')
        self.j = Journal.objects.create(name='Journal A', slug='ja', abbreviation='JA')
        self.other = Journal.objects.create(name='Journal B', slug='jb', abbreviation='JB')
        JournalRole.objects.create(user=self.chief, journal=self.j, role=JournalRole.ROLE_CHIEF_EDITOR)

    def as_(self, user):
        self.client.force_login(user)
        return self.client


# ------------------------------------------------------------------- access

class AccessTests(Base):
    def test_django_admin_is_for_owners_only(self):
        self.assertEqual(self.as_(self.owner).get('/admin/').status_code, 200)
        self.assertEqual(self.as_(self.admin).get('/admin/').status_code, 302)
        self.assertEqual(self.as_(self.admin).get('/console/settings').status_code, 200)
        self.assertEqual(self.as_(self.admin).get('/api/v1/settings/').status_code, 200)

    def roles(self, who, target, on):
        return self.as_(who).put(f'/api/v1/users/{target.pk}/roles/', {'is_super_admin': on, 'roles': []}, content_type=J)

    def test_making_a_super_admin_never_gives_django_admin(self):
        r = self.roles(self.owner, self.author, True)
        self.assertEqual(r.status_code, 200, r.content)
        self.author.refresh_from_db()
        self.assertEqual((self.author.is_staff, self.author.is_superuser), (True, False))
        self.assertFalse(r.json()['is_owner'])

    def test_console_admin_cannot_touch_an_owner(self):
        self.assertEqual(self.roles(self.admin, self.owner, False).status_code, 403)
        r = self.client.post(f'/api/v1/users/{self.owner.pk}/active/', {'is_active': False}, content_type=J)
        self.assertEqual(r.status_code, 403)
        self.owner.refresh_from_db()
        self.assertTrue(self.owner.is_active and self.owner.is_superuser)


# ------------------------------------------------------------------- google

@override_settings(GOOGLE_CLIENT_ID='cid', GOOGLE_CLIENT_SECRET='secret')
class GoogleTests(Base):
    def go(self, nxt='', **claims):
        """Run the whole round trip with Google's reply faked at the HTTP layer."""
        r = self.client.get('/auth/google/', {'next': nxt})
        sent = {k: v[0] for k, v in parse_qs(urlparse(r['Location']).query).items()}
        self.assertEqual(sent['redirect_uri'], 'http://testserver/auth/google/callback/')
        body = {'iss': 'https://accounts.google.com', 'aud': 'cid', 'exp': time.time() + 600, 'nonce': sent['nonce'],
                'sub': '111', 'email': 'New@gmail.com', 'email_verified': True, 'given_name': 'Ngozi', 'family_name': 'Obi',
                **claims}
        token = 'h.' + base64.urlsafe_b64encode(json.dumps(body).encode()).decode().rstrip('=') + '.s'
        with mock.patch.object(google_auth.requests, 'post') as post:
            post.return_value.ok = True
            post.return_value.json.return_value = {'id_token': token}
            return self.client.get('/auth/google/callback/', {'code': 'c', 'state': sent['state']})

    def signed_in(self):
        return self.client.session.get('_auth_user_id')

    def test_new_person_gets_an_account(self):
        r = self.go(nxt='/submissions/new/')
        self.assertRedirects(r, '/submissions/new/', fetch_redirect_response=False)
        u = User.objects.get(email='new@gmail.com')
        self.assertEqual((u.first_name, u.google_sub, u.has_usable_password(), u.is_staff), ('Ngozi', '111', False, False))
        self.assertEqual(self.signed_in(), str(u.pk))

    def test_returning_person_matched_by_google_id_not_email(self):
        User.objects.filter(pk=self.author.pk).update(google_sub='111')
        self.go(email='changed@gmail.com')
        self.assertEqual(self.signed_in(), str(self.author.pk))
        self.assertFalse(User.objects.filter(email='changed@gmail.com').exists())

    def test_password_account_needs_its_password_once(self):
        r = self.go(email=self.author.email)
        self.assertIn('google=link', r['Location'])
        self.assertIsNone(self.signed_in())
        self.assertEqual(self.client.post('/api/v1/auth/login/', {'email': self.author.email, 'password': 'pw'},
                                          content_type=J).status_code, 200)
        self.author.refresh_from_db()
        self.assertEqual(self.author.google_sub, '111')
        self.client.logout()
        self.go(email=self.author.email)
        self.assertEqual(self.signed_in(), str(self.author.pk))

    def test_waiting_link_is_not_given_to_someone_else(self):
        self.go(email=self.author.email)
        self.client.post('/api/v1/auth/login/', {'email': self.chief.email, 'password': 'pw'}, content_type=J)
        self.assertFalse(User.objects.filter(google_sub='111').exists())

    def test_invited_person_can_start_with_google(self):
        u = User.objects.create_user('invited@gmail.com')
        self.go(email='invited@gmail.com')
        self.assertEqual(self.signed_in(), str(u.pk))

    def test_refusals(self):
        for claims in ({'email_verified': False}, {'aud': 'someone-else'}, {'exp': 1}, {'nonce': 'x'}, {'iss': 'https://evil.example'}):
            self.assertIn('/login/?google=', self.go(**claims)['Location'], claims)
            self.assertIsNone(self.signed_in())
        self.assertIn('google=expired', self.client.get('/auth/google/callback/', {'code': 'c', 'state': 'bad'})['Location'])
        User.objects.create_user('gone@gmail.com', google_sub='222', is_active=False)
        self.assertIn('google=inactive', self.go(sub='222')['Location'])

    def test_never_redirects_off_site(self):
        self.assertEqual(self.go(nxt='https://evil.example/')['Location'], '/dashboard/')

    def test_switch_and_status(self):
        self.assertTrue(self.client.get('/api/v1/public/site/').json()['google_sign_in'])
        s = SiteSettings.load(); s.google_sign_in = False; s.save()
        self.assertFalse(self.client.get('/api/v1/public/site/').json()['google_sign_in'])
        self.assertIn('google=off', self.client.get('/auth/google/')['Location'])

    @override_settings(GOOGLE_CLIENT_ID='')
    def test_hidden_without_keys(self):
        self.assertFalse(self.client.get('/api/v1/public/site/').json()['google_sign_in'])

    def test_google_account_can_add_a_password_by_email(self):
        self.go()
        self.client.logout()
        mail.outbox.clear()
        self.client.post('/api/v1/auth/password-reset/', {'email': 'new@gmail.com'}, content_type=J)
        self.assertEqual(mail.outbox[-1].to, ['new@gmail.com'])


# --------------------------------------------------------------------- fees

@KEYS
class ProcessingFeeTests(Base):
    def setUp(self):
        super().setUp()
        self.fee = JournalFee.objects.create(journal=self.j, amount=30000, submission_amount=4000, submission_active=True)

    def submit(self):
        mail.outbox.clear()
        r = self.as_(self.author).post('/api/v1/account/submissions/', {
            'journal': self.j.pk, 'title': 'T', 'document': SimpleUploadedFile('m.docx', b'x')})
        self.assertEqual(r.status_code, 201, r.content)
        return Submission.objects.get(pk=r.json()['id']), r.json()

    def to(self):
        return {a for m in mail.outbox for a in m.to}

    def pay(self, sub, verify=None):
        with mock.patch.object(paystack, 'initialize_transaction', return_value={'authorization_url': 'https://p.test/x'}) as init, \
                mock.patch.object(paystack, 'verify_transaction', return_value=verify) as ver:
            r = self.as_(self.author).post(f'/submissions/{sub.pk}/pay/')
        return r, init, ver

    def confirm(self, payment, **data):
        with mock.patch.object(paystack, 'verify_transaction',
                               return_value={'status': 'success', 'reference': payment.reference, **data}):
            return self.as_(self.author).get('/payments/callback/', {'reference': payment.reference})

    def test_editors_hear_only_after_payment(self):
        sub, row = self.submit()
        self.assertEqual((row['fee_due'], row['status_label']), ('processing', 'Processing fee due'))
        self.assertEqual(self.to(), {self.author.email})
        self.assertIn('4,000.00', mail.outbox[0].body)
        r, init, _ = self.pay(sub)
        self.assertEqual(r['Location'], 'https://p.test/x')
        self.assertEqual(init.call_args.kwargs['amount_kobo'], 400000)
        mail.outbox.clear()
        self.assertIn('payment=success', self.confirm(sub.payments.get())['Location'])
        self.assertIn(self.chief.email, self.to())
        n = len(mail.outbox)
        self.confirm(sub.payments.get())                    # a refresh doesn't announce it twice
        self.assertEqual(len(mail.outbox), n)
        self.assertIsNone(Submission.objects.get(pk=sub.pk).submission_fee_due)

    def test_paying_it_does_not_settle_the_publication_fee(self):
        sub, _ = self.submit()
        self.confirm(sub.payments.get())
        Submission.objects.filter(pk=sub.pk).update(status='approved')
        sub = Submission.objects.get(pk=sub.pk)
        self.assertTrue(sub.requires_payment)
        _, init, _ = self.pay(sub)
        self.assertEqual(init.call_args.kwargs['amount_kobo'], 3000000)

    def test_editor_is_held_back_until_waived(self):
        sub, _ = self.submit()
        url = f'/api/v1/submissions/{sub.pk}/'
        d = self.as_(self.chief).get(url).json()
        self.assertEqual((d['status_label'], d['actions']['upload_review_copy'], d['actions']['waive_fee'], d['actions']['reject']),
                         ('Awaiting fee', False, True, True))
        copy = {'document': SimpleUploadedFile('r.docx', b'x')}
        self.assertEqual(self.client.post(url + 'review-copy/', copy).status_code, 400)
        mail.outbox.clear()
        r = self.client.post(url + 'waive-fee/', {'reason': 'Student'}, content_type=J)
        self.assertEqual(r.status_code, 200, r.content)
        self.assertTrue(r.json()['actions']['upload_review_copy'])
        self.assertIn(self.author.email, self.to())
        self.assertEqual(self.client.post(url + 'review-copy/', {'document': SimpleUploadedFile('r.docx', b'x')}).status_code, 201)

    def test_second_try_uses_a_new_reference(self):
        sub, _ = self.submit()
        first = sub.payments.get().reference
        self.pay(sub)
        r, init, ver = self.pay(sub, verify={'status': 'abandoned'})
        self.assertEqual(r['Location'], 'https://p.test/x')
        ver.assert_called_once_with(first)
        self.assertNotEqual(init.call_args.kwargs['reference'], first)
        # money for the first try still counts if it arrives late
        self.confirm(Payment.objects.get(reference=first))
        self.assertIsNone(Submission.objects.get(pk=sub.pk).submission_fee_due)

    def test_second_try_notices_the_first_went_through(self):
        sub, _ = self.submit()
        self.pay(sub)
        r, init, _ = self.pay(sub, verify={'status': 'success', 'amount': 400000})
        self.assertIn('payment=success', r['Location'])
        init.assert_not_called()

    def test_unknown_or_processing_never_charges_twice(self):
        sub, _ = self.submit()
        self.pay(sub)
        for verify, outcome in ((None, 'error'), ({'status': 'processing'}, 'pending')):
            r, init, _ = self.pay(sub, verify=verify)
            self.assertIn(f'payment={outcome}', r['Location'])
            init.assert_not_called()

    def test_short_payment_is_not_accepted(self):
        sub, _ = self.submit()
        self.assertIn('payment=error', self.confirm(sub.payments.get(), amount=100)['Location'])
        self.assertIsNotNone(Submission.objects.get(pk=sub.pk).submission_fee_due)

    def test_fee_changes_leave_existing_manuscripts_alone(self):
        self.fee.submission_active = False; self.fee.save()
        sub, row = self.submit()
        self.assertIsNone(row['fee_due'])
        self.fee.submission_active = True; self.fee.save()
        self.assertIsNone(Submission.objects.get(pk=sub.pk).submission_fee_due)

    def test_not_charged_while_online_payment_is_off(self):
        with override_settings(PAYSTACK_SECRET_KEY=''):
            _, row = self.submit()
            self.assertIsNone(row['fee_due'])
            self.assertIsNone(self.client.get('/api/v1/public/journals/ja/fees/').json()['submission_fee'])
        self.assertEqual(self.client.get('/api/v1/public/journals/ja/fees/').json()['submission_fee'], 'NGN 4,000.00')

    def test_admin_sets_fees_and_editor_cannot(self):
        url = f'/api/v1/settings/fees/{self.j.pk}/'
        body = {'amount': '20,000', 'is_active': True, 'submission_amount': '2500', 'submission_active': True, 'note': 'Ask for a waiver.'}
        self.assertEqual(self.as_(self.chief).put(url, body, content_type=J).status_code, 403)
        r = self.as_(self.admin).put(url, body, content_type=J)
        self.assertEqual((r.json()['amount'], r.json()['submission_amount']), ('20000.00', '2500.00'))
        for bad in ('-1', 'NaN', 'Infinity', 'x'):
            self.assertEqual(self.client.put(url, {**body, 'submission_amount': bad}, content_type=J).status_code, 400, bad)

    def test_ledger_is_limited_to_your_journals(self):
        sub, _ = self.submit()
        self.confirm(sub.payments.get())
        d = self.as_(self.chief).get('/api/v1/payments/').json()
        self.assertEqual((d['total'], d['received'], d['can_edit_fees']), (1, [{'currency': 'NGN', 'total': '4,000.00'}], False))
        JournalRole.objects.filter(user=self.chief).update(journal=self.other)
        self.assertEqual(self.client.get('/api/v1/payments/').json()['total'], 0)
        self.assertEqual(self.as_(self.author).get('/api/v1/payments/').status_code, 403)


class TimelineTests(Base):
    def test_author_sees_stages_but_never_reviewers(self):
        sub = Submission.objects.create(author=self.author, journal=self.j, title='T', document='x.docx')
        for action, details in (('Submission created', {}), ('Assigned to Reviewer', {'assigned_to': 'secret@t.ng'}),
                                ('Assigned to Reviewer', {'assigned_to': 'secret2@t.ng'}), ('Reviewer withdrawn', {'reviewer': 'secret@t.ng'}),
                                ('Submission approved', {'notes': 'private'})):
            SubmissionLog.objects.create(submission=sub, action=action, details=details)
        r = self.as_(self.author).get(f'/api/v1/account/submissions/{sub.pk}/')
        self.assertEqual([t['label'] for t in r.json()['timeline']], ['Submitted', 'Sent to peer reviewers', 'Accepted'])
        self.assertNotContains(r, 'secret')
        self.assertNotContains(r, 'private')


# --------------------------------------------------------------- site pages

class SitePageTests(Base):
    def test_about_is_live_and_privacy_waits_for_approval(self):
        self.assertContains(self.client.get('/about/'), 'University of Jos')
        self.assertEqual(self.client.get('/p/privacy/').status_code, 404)
        self.assertEqual(self.client.get('/api/v1/public/pages/privacy/').status_code, 404)
        self.assertEqual([p['path'] for p in self.client.get('/api/v1/public/site/').json()['pages']], ['/about/'])
        self.assertEqual(self.client.get('/contact/').status_code, 200)

    def test_admin_edits_pages(self):
        about = SitePage.objects.get(slug='about')
        url = f'/api/v1/site-pages/{about.pk}/'
        self.assertEqual(self.as_(self.chief).patch(url, {'title': 'X'}, content_type=J).status_code, 403)
        r = self.as_(self.admin).patch(url, {'content': '<p>New</p><script>x</script>'}, content_type=J)
        self.assertEqual(r.status_code, 200, r.content)
        self.assertNotIn('script', r.json()['content'])
        self.assertEqual(self.client.delete(url).status_code, 400)
        r = self.client.post('/api/v1/site-pages/', {'title': 'Terms of use', 'content': '<p>Hi</p>', 'is_published': True}, content_type=J)
        self.assertEqual((r.status_code, r.json()['path']), (201, '/p/terms-of-use/'))
        self.assertContains(self.client.get('/p/terms-of-use/'), 'Hi')
        self.assertContains(self.client.get('/sitemap.xml'), '/p/terms-of-use/')
        self.assertEqual(self.client.delete(f"/api/v1/site-pages/{r.json()['id']}/").status_code, 204)

    def test_analytics_id_is_checked(self):
        c = self.as_(self.admin)
        self.assertEqual(c.patch('/api/v1/settings/', {'analytics_id': "G-1');x"}, content_type=J).status_code, 400)
        self.assertEqual(c.patch('/api/v1/settings/', {'analytics_id': 'g-ab12cd34ef'}, content_type=J).status_code, 200)
        self.assertEqual(c.get('/api/v1/public/site/').json()['analytics_id'], 'G-AB12CD34EF')
