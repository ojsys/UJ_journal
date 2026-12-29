"""Proofs: the typeset PDF an author checks before their article is published.

An editor with a production role sends a PDF; the author approves it or asks for
corrections. An approved proof becomes the article's PDF, so readers get exactly
what the author signed off. Only articles that came from a submission have an
author to ask; ones entered by staff are unaffected.
"""
from django.core.files.base import ContentFile
from django.db import transaction
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404
from django.urls import reverse
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .. import emails
from ..models import Article, GalleyProof, SiteSettings, Submission, SubmissionLog
from ..permissions import PRODUCTION_ROLES, has_journal_role

MAX_PROOF = 20 * 1024 * 1024


def _submission(article):
    return Submission.objects.filter(published_article=article).select_related('journal', 'author').first()


def _row(p):
    return {
        'id': p.pk, 'status': p.status, 'status_label': p.get_status_display(), 'note': p.note,
        'author_note': p.author_note, 'sent_at': p.sent_at, 'responded_at': p.responded_at,
        'url': reverse('download_proof', args=[p.pk]),
    }


def proof_state(article):
    """For editors: whether a proof can be sent, and how the latest one stands."""
    latest = article.proofs.first()
    from_submission = Submission.objects.filter(published_article=article).exists()
    return {'can_send': from_submission and article.status != 'published',
            'latest': _row(latest) if latest else None}


def author_proof(sub):
    """For the author: the latest proof of their article, if one was sent."""
    if not sub.published_article_id:
        return None
    latest = sub.published_article.proofs.first()
    return _row(latest) if latest else None


def publish_blockers(articles):
    """Articles that can't be published yet because of their proof."""
    required = SiteSettings.load().require_proof_approval
    out = []
    for a in articles:
        if a.status == 'published' or not Submission.objects.filter(published_article=a).exists():
            continue
        latest = a.proofs.first()
        if (latest is None and required) or (latest and latest.status != GalleyProof.STATUS_APPROVED):
            out.append(a)
    return out


class ArticleProof(APIView):
    """Send a proof to the author (POST) or withdraw the one they have (DELETE)."""
    permission_classes = (IsAuthenticated,)

    def load(self, request, pk):
        article = get_object_or_404(Article.objects.select_related('journal', 'issue__journal'), pk=pk)
        journal = article.issue.journal if article.issue_id else article.journal
        if not has_journal_role(request.user, journal, roles=PRODUCTION_ROLES):
            raise PermissionDenied('You do not have the production role this needs on this journal.')
        sub = _submission(article)
        if sub is None:
            raise ValidationError('This article wasn’t submitted by an author, so there is no one to send a proof to.')
        if article.status == 'published':
            raise ValidationError('This article is already published.')
        return article, sub

    def post(self, request, pk):
        article, sub = self.load(request, pk)
        f = request.FILES.get('file')
        if not f or not f.name.lower().endswith('.pdf') or f.read(5) != b'%PDF-':
            raise ValidationError({'file': 'Upload the proof as a PDF.'})
        f.seek(0)
        if f.size > MAX_PROOF:
            raise ValidationError({'file': 'The PDF must be 20 MB or smaller.'})
        note = (request.data.get('note') or '').strip()
        with transaction.atomic():
            p = GalleyProof.objects.create(article=article, file=f, note=note, sent_by=request.user)
            SubmissionLog.objects.create(submission=sub, user=request.user, action='Proof sent to author',
                                         details={'proof': p.pk})
        sent = emails.send_templated_email('proof_ready', [sub.author.email], {
            **emails.submission_context(sub, request), 'editor_note': emails.note(note)}, journal=sub.journal)
        return Response({**proof_state(article), 'email_sent': sent}, status=201)

    def delete(self, request, pk):
        article, sub = self.load(request, pk)
        latest = article.proofs.first()
        if latest is None or latest.status == GalleyProof.STATUS_APPROVED:
            raise ValidationError('There is no open proof to withdraw.')
        with transaction.atomic():
            # The whole open exchange goes: an older "asked for corrections" must not start blocking again.
            article.proofs.exclude(status=GalleyProof.STATUS_APPROVED).delete()
            SubmissionLog.objects.create(submission=sub, user=request.user, action='Proof withdrawn', details={})
        return Response(proof_state(article))


def answer_proof(sub, request):
    """The author's answer to their latest proof."""
    from ..models import JournalRole
    decision = request.data.get('decision')
    notes = (request.data.get('notes') or '').strip()
    if decision not in ('approve', 'changes'):
        raise ValidationError({'decision': 'Choose approve or changes.'})
    if decision == 'changes' and not notes:
        raise ValidationError({'notes': 'Tell the editors what to correct.'})
    with transaction.atomic():
        p = (GalleyProof.objects.select_for_update().filter(article_id=sub.published_article_id).first()
             if sub.published_article_id else None)
        if p is None or p.status != GalleyProof.STATUS_SENT:
            raise ValidationError('There is no proof waiting for your answer.')
        article = p.article
        if article.status == 'published':
            raise ValidationError('This article is already published.')
        p.status = GalleyProof.STATUS_APPROVED if decision == 'approve' else GalleyProof.STATUS_CHANGES
        p.author_note, p.responded_at = notes, timezone.now()
        p.save(update_fields=['status', 'author_note', 'responded_at'])
        if decision == 'approve':
            with p.file.open('rb') as fh:
                article.file.save(f'article-{article.pk}.pdf', ContentFile(fh.read()), save=False)
            article.save(update_fields=['file', 'updated_at'])
        outcome = 'Proof approved' if decision == 'approve' else 'Corrections requested on the proof'
        SubmissionLog.objects.create(submission=sub, user=request.user, action=outcome, details={'notes': notes})
    emails.send_templated_email(
        'editor_proof_response',
        emails.journal_editor_emails(sub.journal, roles=(JournalRole.ROLE_CHIEF_EDITOR, JournalRole.ROLE_MANAGING_EDITOR)),
        {**emails.submission_context(sub, request), 'proof_outcome': outcome, 'author_notes': notes or '(none)'},
        journal=sub.journal)


def download_proof(request, pk):
    """The proof PDF, for the submitting author and the journal's production editors."""
    if not request.user.is_authenticated:
        from django.contrib.auth.views import redirect_to_login
        return redirect_to_login(request.get_full_path())
    p = get_object_or_404(GalleyProof.objects.select_related('article__journal', 'article__issue__journal'), pk=pk)
    journal = p.article.issue.journal if p.article.issue_id else p.article.journal
    sub = _submission(p.article)
    if not ((sub and sub.author_id == request.user.pk) or has_journal_role(request.user, journal, roles=PRODUCTION_ROLES)):
        raise Http404
    stem = sub.anonymized_identifier if sub else f'article-{p.article_id}'
    return FileResponse(p.file.open('rb'), filename=f'{stem}-proof.pdf', content_type='application/pdf')
