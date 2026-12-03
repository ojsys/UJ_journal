"""Site settings screen (super admins), plus the articles CSV export."""
import csv

from django.conf import settings
from django.db.models import Q, Sum
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.urls import reverse
from django.utils import timezone
from rest_framework import serializers
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from ..models import Article, ArticleMetric, Journal, JournalFee, SiteSettings
from .permissions import IsSiteAdmin

MAX_IMAGE = 2 * 1024 * 1024


class SiteSettingsSerializer(serializers.ModelSerializer):
    logo = serializers.ImageField(required=False, allow_null=True)
    favicon = serializers.ImageField(required=False, allow_null=True)

    class Meta:
        model = SiteSettings
        fields = (
            'site_title', 'site_description', 'logo', 'favicon', 'contact_email', 'contact_phone',
            'postal_address', 'footer_text', 'show_call_for_papers', 'call_for_papers_text', 'maintenance_mode',
            'manuscript_id_style', 'reviewers_per_manuscript', 'review_days', 'revision_days',
            'max_active_reviews', 'accept_reviewer_applications', 'email_sender_name',
        )
        extra_kwargs = {
            'site_title': {'max_length': 100},
            'reviewers_per_manuscript': {'min_value': 1, 'max_value': 10},
            'review_days': {'min_value': 1, 'max_value': 365},
            'revision_days': {'min_value': 1, 'max_value': 365},
            'max_active_reviews': {'min_value': 1, 'max_value': 50},
        }

    def _image(self, value):
        if value and value.size > MAX_IMAGE:
            raise ValidationError('Images must be 2 MB or smaller.')
        return value

    validate_logo = _image
    validate_favicon = _image

    def to_representation(self, obj):
        data = super().to_representation(obj)
        req = self.context.get('request')
        for f in ('logo', 'favicon'):
            file = getattr(obj, f)
            data[f] = (req.build_absolute_uri(file.url) if req else file.url) if file else None
        return data


def _status(request):
    """Read-only facts the screen shows alongside the editable settings."""
    secret = settings.PAYSTACK_SECRET_KEY or ''
    public = settings.PAYSTACK_PUBLIC_KEY or ''
    mode = 'live' if secret.startswith('sk_live') else 'test' if secret.startswith('sk_test') else None
    backend = settings.EMAIL_BACKEND.rsplit('.', 2)[-2]
    host = getattr(settings, 'EMAIL_HOST', '') if backend == 'smtp' else ''
    fees = []
    for j in Journal.objects.order_by('name'):
        fee = JournalFee.objects.filter(journal=j).first()
        fees.append({
            'journal': j.pk, 'short_name': j.short_name, 'name': j.name, 'color': j.color,
            'amount': str(fee.amount) if fee else '0.00', 'currency': fee.currency if fee else 'NGN',
            'is_active': bool(fee and fee.is_active),
        })
    views = ArticleMetric.objects.filter(kind=ArticleMetric.KIND_VIEW).aggregate(n=Sum('count'))['n'] or 0
    return {
        'paystack': {
            'connected': bool(secret and public), 'mode': mode,
            'public_key': (public[:12] + '…' + public[-4:]) if len(public) > 16 else public,
            'webhook_url': request.build_absolute_uri(reverse('paystack_webhook')),
        },
        'fees': fees,
        'email': {
            'from_address': str(settings.DEFAULT_FROM_EMAIL),
            'backend': backend,
            'host': host,
            'delivers': backend == 'smtp',
        },
        'analytics': {'views_counted': views},
    }


class SiteSettingsView(APIView):
    permission_classes = (IsAuthenticated, IsSiteAdmin)

    def _payload(self, request, obj):
        return {'settings': SiteSettingsSerializer(obj, context={'request': request}).data, **_status(request)}

    def get(self, request):
        return Response(self._payload(request, SiteSettings.load()))

    def patch(self, request):
        obj = SiteSettings.load()
        data = request.data
        if hasattr(data, 'getlist'):  # multipart: flatten, keep files as files
            data = {k: data.get(k) for k in data.keys()}
        for f in ('logo', 'favicon'):
            if str(data.pop(f'remove_{f}', '')).lower() in ('1', 'true'):
                getattr(obj, f).delete(save=False)
                setattr(obj, f, None)
        ser = SiteSettingsSerializer(obj, data=data, partial=True, context={'request': request})
        ser.is_valid(raise_exception=True)
        ser.save()
        return Response(self._payload(request, obj))


class JournalFeeView(APIView):
    permission_classes = (IsAuthenticated, IsSiteAdmin)

    def put(self, request, journal_id):
        journal = get_object_or_404(Journal, pk=journal_id)
        try:
            from decimal import Decimal, InvalidOperation
            amount = Decimal(str(request.data.get('amount', '0')).replace(',', ''))
        except InvalidOperation:
            raise ValidationError({'amount': 'Enter an amount, e.g. 25000.'})
        if amount < 0 or amount >= Decimal('100000000'):
            raise ValidationError({'amount': 'Enter an amount between 0 and 99,999,999.'})
        fee, _ = JournalFee.objects.get_or_create(journal=journal)
        fee.amount = amount
        fee.is_active = bool(request.data.get('is_active')) and amount > 0
        fee.save()
        return Response(next(f for f in _status(request)['fees'] if f['journal'] == journal.pk))


class TestEmailView(APIView):
    permission_classes = (IsAuthenticated, IsSiteAdmin)

    def post(self, request):
        from django.core.mail import send_mail
        from ..utils import get_from_email
        try:
            send_mail(
                subject='Test email from Jos eJournals',
                message=('This is a test from Site settings. If you can read it, outgoing email works.\n\n'
                         f'Sent {timezone.localtime():%d %b %Y, %H:%M}.'),
                from_email=get_from_email(), recipient_list=[request.user.email], fail_silently=False,
            )
        except Exception as e:
            raise ValidationError(f'Sending failed: {e}')
        return Response({'sent_to': request.user.email})


class ArticlesCsvExport(APIView):
    """Every article with its journal, issue, authors and usage counts."""
    permission_classes = (IsAuthenticated, IsSiteAdmin)

    def get(self, request):
        response = HttpResponse(content_type='text/csv; charset=utf-8')
        stamp = timezone.localdate().isoformat()
        response['Content-Disposition'] = f'attachment; filename="articles-{stamp}.csv"'
        response.write('﻿')  # so Excel reads UTF-8 names correctly
        w = csv.writer(response)
        w.writerow(['ID', 'Title', 'Journal', 'Volume', 'Issue', 'Year', 'Pages', 'Authors', 'Status',
                    'Published', 'DOI', 'Keywords', 'Views', 'Downloads', 'URL'])
        qs = (Article.objects.select_related('journal', 'issue', 'author')
              .prefetch_related('authors')
              .annotate(views=Sum('metrics__count', filter=Q(metrics__kind=ArticleMetric.KIND_VIEW)),
                        downloads=Sum('metrics__count', filter=Q(metrics__kind=ArticleMetric.KIND_DOWNLOAD)))
              .order_by('journal__name', '-issue__year', 'issue__volume', 'issue__number', 'page_start', 'pk'))
        for a in qs:
            names = [x.name for x in a.authors.all()] or [a.author.get_full_name() or a.author.email]
            w.writerow([
                a.pk, a.title, a.journal.short_name if a.journal else '',
                a.issue.volume if a.issue else '', a.issue.number if a.issue else '',
                a.issue.year if a.issue else '', a.page_numbers, '; '.join(names), a.get_status_display(),
                timezone.localtime(a.published_at).date().isoformat() if a.published_at else '',
                a.doi, a.keywords, a.views or 0, a.downloads or 0,
                request.build_absolute_uri(reverse('article_detail', args=[a.pk])),
            ])
        return response
