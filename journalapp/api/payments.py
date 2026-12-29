"""Console "Fees & payments": what each journal charges, and every payment.

Editors-in-chief and managing editors see their own journals' payments; only
super admins set the amounts.
"""
from decimal import Decimal, InvalidOperation

from django.core.paginator import Paginator
from django.db.models import Count, Q, Sum
from django.shortcuts import get_object_or_404
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .. import paystack
from ..models import Journal, JournalFee, Payment
from ..permissions import PRODUCTION_ROLES, is_site_admin, journals_for
from .permissions import IsJournalStaff, IsSiteAdmin


def fee_row(journal):
    fee = JournalFee.objects.filter(journal=journal).first() or JournalFee(journal=journal, is_active=False)
    return {
        'journal': journal.pk, 'short_name': journal.short_name, 'name': journal.name, 'color': journal.color,
        'slug': journal.slug, 'currency': fee.currency, 'note': fee.note,
        'amount': f'{fee.amount:.2f}', 'is_active': fee.is_active,
        'submission_amount': f'{fee.submission_amount:.2f}', 'submission_active': fee.submission_active,
    }


def _amount(data, field):
    try:
        amount = Decimal(str(data.get(field) or '0').replace(',', '').strip())
    except InvalidOperation:
        raise ValidationError({field: 'Enter an amount, e.g. 25000.'})
    if not amount.is_finite() or amount < 0 or amount >= Decimal('100000000'):
        raise ValidationError({field: 'Enter an amount between 0 and 99,999,999.'})
    return amount


class JournalFeeView(APIView):
    """Set one journal's fees. New amounts apply from now on; payments already asked for keep theirs."""
    permission_classes = (IsAuthenticated, IsSiteAdmin)

    def put(self, request, journal_id):
        journal = get_object_or_404(Journal, pk=journal_id)
        d = request.data
        fee = JournalFee.objects.filter(journal=journal).first() or JournalFee(journal=journal)
        fee.amount = _amount(d, 'amount')
        fee.is_active = bool(d.get('is_active')) and fee.amount > 0
        if 'submission_amount' in d or 'submission_active' in d:
            fee.submission_amount = _amount(d, 'submission_amount')
            fee.submission_active = bool(d.get('submission_active')) and fee.submission_amount > 0
        if 'note' in d:
            fee.note = str(d['note'] or '').strip()[:1000]
        fee.save()
        return Response(fee_row(journal))


class Payments(APIView):
    """``?journal=&kind=&status=&q=&page=``"""
    permission_classes = (IsAuthenticated, IsJournalStaff)
    journal_roles = PRODUCTION_ROLES

    def get(self, request):
        journals = journals_for(request.user, roles=PRODUCTION_ROLES)
        p = request.query_params
        qs = Payment.objects.filter(submission__journal__in=journals)
        if p.get('journal', '').isdigit():
            qs = qs.filter(submission__journal_id=p['journal'])
        if p.get('kind') in dict(Payment.KIND_CHOICES):
            qs = qs.filter(kind=p['kind'])
        q = p.get('q', '').strip()
        if q:
            qs = qs.filter(Q(reference__icontains=q) | Q(submission__anonymized_identifier__icontains=q)
                           | Q(author__email__icontains=q) | Q(author__first_name__icontains=q)
                           | Q(author__last_name__icontains=q))
        counts = {r['status']: r['n'] for r in qs.order_by().values('status').annotate(n=Count('pk'))}
        received = [{'currency': r['currency'], 'total': f"{r['total']:,.2f}"} for r in
                    qs.filter(status='success').order_by('currency').values('currency').annotate(total=Sum('amount'))]
        if p.get('status') in dict(Payment.STATUS_CHOICES):
            qs = qs.filter(status=p['status'])
        page = Paginator(qs.select_related('submission__journal', 'author', 'waived_by')
                         .order_by('-created_at', '-pk'), 25).get_page(p.get('page'))
        return Response({
            'results': [{
                'id': x.pk, 'reference': x.reference, 'kind': x.get_kind_display(), 'status': x.status,
                'amount': f'{x.currency} {x.amount:,.2f}', 'created_at': x.created_at, 'paid_at': x.paid_at,
                'author': x.author.get_full_name() or x.author.email, 'submission': x.submission_id,
                'manuscript_id': x.submission.anonymized_identifier,
                'journal': {'short_name': x.submission.journal.short_name, 'color': x.submission.journal.color},
                'waived_by': (x.waived_by.get_full_name() or x.waived_by.email) if x.waived_by else '',
                'waiver_reason': x.waiver_reason,
            } for x in page.object_list],
            'counts': counts, 'received': received,
            'page': page.number, 'pages': page.paginator.num_pages, 'total': page.paginator.count,
            'fees': [fee_row(j) for j in journals.order_by('name')],
            'can_edit_fees': is_site_admin(request.user), 'online': paystack.is_configured(),
        })
