"""
Author payments via Paystack.

A journal can charge two fees (``JournalFee``). The *processing* fee is asked
for on submission: editors are only told about the manuscript, and can only act
on it, once it is settled. The *publication* fee is asked for on acceptance:
the article waits at ``awaiting_payment``. An editor can waive either. The webhook
is the authoritative confirmation (a user who closes the tab must still be
credited); the browser callback is a convenience that verifies server-side.
"""
import json
import logging
import uuid

from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.http import HttpResponse, HttpResponseBadRequest
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from . import paystack
from .models import Payment, Submission
from .permissions import DECISION_ROLES, has_journal_role

logger = logging.getLogger('journalapp')


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _new_reference():
    return f"UJ-{uuid.uuid4().hex[:20]}"


def _pending_payment(submission):
    """The open publication-fee payment for a submission, if any."""
    return submission.payments.filter(kind=Payment.PUBLICATION, status='pending').first()


def ensure_payment_requested(submission, request):
    """Move a submission to awaiting_payment, create a pending Payment if needed,
    and email the author a pay link. Idempotent — reuses an open pending row."""
    fee = submission.active_fee
    if fee is None:
        return None

    payment = _pending_payment(submission)
    if payment is None:
        payment = Payment.objects.create(
            submission=submission,
            author=submission.author,
            amount=fee.amount,
            currency=fee.currency,
            reference=_new_reference(),
        )

    if submission.status != 'awaiting_payment':
        submission.status = 'awaiting_payment'
        submission.save(update_fields=['status'])

    from . import emails
    emails.send_templated_email('payment_request', [submission.author.email], {
        **emails.submission_context(submission, request),
        'amount': f'{fee.currency} {fee.amount:,.2f}',
        'payment_url': request.build_absolute_uri(reverse('submission_detail', args=[submission.pk])),
    }, journal=submission.journal)

    return payment


def request_submission_fee(submission):
    """Start a new manuscript's processing-fee payment, if its journal charges one."""
    fee = getattr(submission.journal, 'fee', None)
    amount = fee.submission_charge if fee else None
    if amount is None:
        return None
    return Payment.objects.create(
        submission=submission, author=submission.author, kind=Payment.SUBMISSION,
        amount=amount, currency=fee.currency, reference=_new_reference())


def announce_submission(submission, request):
    """Tell the author it arrived and the editors it's there. With a processing
    fee this happens once the fee is settled; until then the author is asked to pay."""
    from . import emails
    ctx = emails.submission_context(submission, request)
    due = submission.submission_fee_due
    if due:
        emails.send_templated_email('submission_fee_request', [submission.author.email], {
            **ctx, 'amount': f'{due.currency} {due.amount:,.2f}', 'payment_url': ctx['submission_url'],
        }, journal=submission.journal)
        return
    emails.send_templated_email('submission_received', [submission.author.email], ctx, journal=submission.journal)
    emails.send_templated_email('editor_new_submission', emails.journal_editor_emails(submission.journal), ctx,
                                journal=submission.journal)


def _mark_success(payment, paystack_data, request):
    """Mark a payment successful, once, and let the manuscript move on.

    The webhook and the browser callback often arrive together, hence the lock.
    """
    from .submission_views import log_submission_action
    with transaction.atomic():
        payment = Payment.objects.select_for_update().get(pk=payment.pk)
        if payment.status == 'success':
            return True
        paid = paystack_data.get('amount')
        if isinstance(paid, int) and paid < payment.amount_kobo:
            logger.error('Payment %s: received %s, expected %s', payment.reference, paid, payment.amount_kobo)
            return False
        submission = payment.submission
        releases = payment.kind == Payment.SUBMISSION and submission.submission_fee_due is not None
        payment.status = 'success'
        payment.paid_at = timezone.now()
        payment.paystack_reference = str(paystack_data.get('reference', payment.reference))
        payment.raw_response = paystack_data
        payment.save()
        if payment.kind == Payment.PUBLICATION and submission.status == 'awaiting_payment':
            submission.status = 'approved'
            submission.save(update_fields=['status'])
        log_submission_action(
            submission, None, f'{payment.get_kind_display()} paid',
            {'reference': payment.reference, 'amount': str(payment.amount)})
    if releases:
        announce_submission(submission, request)
    return True


# ---------------------------------------------------------------------------
# Author: pay
# ---------------------------------------------------------------------------

def _back(pk, outcome):
    """To the manuscript's page, which explains ``?payment=<outcome>``."""
    return redirect(f"{reverse('submission_detail', args=[pk])}?payment={outcome}")


@login_required
@require_POST
def pay(request, pk):
    submission = get_object_or_404(Submission, pk=pk, author=request.user)
    payment = submission.submission_fee_due
    if payment is None:
        if not submission.requires_payment or submission.status not in ('approved', 'awaiting_payment'):
            return _back(pk, 'none')
    if not paystack.is_configured():
        return _back(pk, 'unavailable')
    if payment is None:
        payment = _pending_payment(submission) or ensure_payment_requested(submission, request)

    if payment.status != 'pending' or payment.raw_response.get('started'):
        # A second try. Paystack refuses a reference it has seen, so first make
        # sure the earlier try didn't go through, then start a fresh one. The old
        # row stays: if its money does arrive, the webhook still finds it.
        data = paystack.verify_transaction(payment.reference)
        if data is None:
            return _back(pk, 'error')
        if data.get('status') == 'success':
            return _back(pk, 'success' if _mark_success(payment, data, request) else 'error')
        if data.get('status') in ('pending', 'processing', 'queued'):
            return _back(pk, 'pending')
        Payment.objects.filter(pk=payment.pk, status='pending').update(status='failed')
        payment = Payment.objects.create(
            submission=submission, author=submission.author, kind=payment.kind, amount=payment.amount,
            currency=payment.currency, reference=_new_reference())

    callback_url = settings.PAYSTACK_CALLBACK_URL or request.build_absolute_uri(reverse('paystack_callback'))
    data = paystack.initialize_transaction(
        email=request.user.email,
        amount_kobo=payment.amount_kobo,
        reference=payment.reference,
        callback_url=callback_url,
        metadata={'submission_id': submission.pk, 'payment_id': payment.pk},
    )
    if not data or 'authorization_url' not in data:
        # Nobody was given a page to pay on, so it's safe to retire this reference.
        Payment.objects.filter(pk=payment.pk, status='pending').update(reference=_new_reference())
        return _back(pk, 'error')
    # Conditional, so a webhook that already confirmed this payment isn't overwritten.
    Payment.objects.filter(pk=payment.pk, status='pending').update(raw_response={'started': True})
    return redirect(data['authorization_url'])


@login_required
def paystack_callback(request):
    """Browser return from Paystack. Verifies server-side, then shows a result."""
    reference = request.GET.get('reference') or request.GET.get('trxref')
    if not reference:
        return redirect('dashboard')

    payment = get_object_or_404(Payment, reference=reference)
    # Only the paying author may resolve their own payment here.
    if payment.author != request.user and not has_journal_role(
        request.user, payment.submission.journal, roles=DECISION_ROLES
    ):
        return redirect('dashboard')

    data = paystack.verify_transaction(reference)
    if data and data.get('status') == 'success':
        return _back(payment.submission_id, 'success' if _mark_success(payment, data, request) else 'error')
    return _back(payment.submission_id, 'pending')


@csrf_exempt
@require_POST
def paystack_webhook(request):
    """Authoritative payment confirmation from Paystack."""
    signature = request.headers.get('x-paystack-signature', '')
    if not paystack.verify_webhook_signature(request.body, signature):
        logger.warning('Rejected Paystack webhook with bad signature')
        return HttpResponseBadRequest('Invalid signature')

    try:
        event = json.loads(request.body.decode('utf-8'))
    except (ValueError, UnicodeDecodeError):
        return HttpResponseBadRequest('Invalid payload')

    if event.get('event') == 'charge.success':
        data = event.get('data', {})
        reference = data.get('reference')
        payment = Payment.objects.filter(reference=reference).first()
        if payment:
            _mark_success(payment, data, request)

    # Always 200 so Paystack stops retrying a handled event.
    return HttpResponse(status=200)
