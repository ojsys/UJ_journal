"""Email templates screen: list, edit (all journals or one), preview, test-send."""
from django.shortcuts import get_object_or_404
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .. import emails
from ..models import EmailTemplate, Journal
from .permissions import IsSiteAdmin


def _def(key):
    d = emails.REGISTRY.get(key)
    if d is None:
        raise NotFound('No such email.')
    return d


def _placeholders(d):
    return [*d.placeholders, *emails.COMMON]


class EmailTemplateList(APIView):
    permission_classes = (IsAuthenticated, IsSiteAdmin)

    def get(self, request):
        rows = {(t.key, t.journal_id): t for t in EmailTemplate.objects.select_related('journal', 'updated_by')}
        out = []
        for key, d in emails.REGISTRY.items():
            base = rows.get((key, None))
            overrides = [t for (k, j), t in rows.items() if k == key and j is not None]
            out.append({
                'key': key, 'name': d.name, 'group': d.group, 'to': d.to, 'when': d.when,
                'subject': base.subject if base else d.subject,
                'enabled': base.enabled if base else True,
                'edited': base is not None,
                'updated_at': base.updated_at if base else None,
                'overrides': [{'journal': t.journal_id, 'short_name': t.journal.short_name,
                               'color': t.journal.color, 'enabled': t.enabled} for t in overrides],
            })
        return Response({'groups': list(emails.GROUPS), 'templates': out})


class EmailTemplateDetail(APIView):
    """GET/PUT/DELETE ``?journal=<id>`` for one journal, otherwise all journals.

    DELETE resets to what applies one level up (the all-journals edit, or the
    built-in default).
    """
    permission_classes = (IsAuthenticated, IsSiteAdmin)

    def _scope(self, request):
        jid = request.query_params.get('journal')
        return get_object_or_404(Journal, pk=jid) if jid and jid != 'all' else None

    def _payload(self, d, journal):
        row = EmailTemplate.objects.filter(key=d.key, journal=journal).select_related('updated_by').first()
        inherited = emails.get_template(d.key, None) if journal else \
            {'subject': d.subject, 'body': d.body, 'enabled': True, 'source': 'default'}
        return {
            'key': d.key, 'name': d.name, 'group': d.group, 'to': d.to, 'when': d.when,
            'journal': journal.pk if journal else None,
            'subject': row.subject if row else inherited['subject'],
            'body': row.body if row else inherited['body'],
            'enabled': row.enabled if row else inherited['enabled'],
            'source': ('journal' if journal else 'all') if row else inherited['source'],
            'inherited': inherited,
            'default': {'subject': d.subject, 'body': d.body},
            'placeholders': _placeholders(d),
            'updated_at': row.updated_at if row else None,
            'updated_by': (row.updated_by.get_full_name() or row.updated_by.email) if row and row.updated_by else None,
        }

    def get(self, request, key):
        return Response(self._payload(_def(key), self._scope(request)))

    def put(self, request, key):
        d = _def(key)
        journal = self._scope(request)
        subject = (request.data.get('subject') or '').strip()
        body = (request.data.get('body') or '').strip()
        errors = {}
        if not subject:
            errors['subject'] = 'Enter a subject.'
        if not body:
            errors['body'] = 'Enter the email text.'
        unknown = sorted(set(emails._PLACEHOLDER.findall(subject + body)) - set(_placeholders(d)))
        if unknown:
            errors['body'] = 'Unknown placeholder: ' + ', '.join('{' + u + '}' for u in unknown)
        if errors:
            raise ValidationError(errors)
        EmailTemplate.objects.update_or_create(key=key, journal=journal, defaults={
            'subject': subject, 'body': body, 'enabled': bool(request.data.get('enabled', True)),
            'updated_by': request.user,
        })
        return Response(self._payload(d, journal))

    def delete(self, request, key):
        d = _def(key)
        journal = self._scope(request)
        EmailTemplate.objects.filter(key=key, journal=journal).delete()
        return Response(self._payload(d, journal))


class EmailTemplatePreview(APIView):
    """Render unsaved text with sample values. ``{"subject", "body", "journal"?, "send_test"?}``."""
    permission_classes = (IsAuthenticated, IsSiteAdmin)

    def post(self, request, key):
        d = _def(key)
        jid = request.data.get('journal')
        journal = get_object_or_404(Journal, pk=jid) if jid else None
        sample = {**emails.SAMPLE}
        if journal:
            for k in ('journal_name', 'journal_abbr', 'editor_signature', 'contact_email'):
                sample.pop(k, None)
        template = {'subject': request.data.get('subject') or d.subject,
                    'body': request.data.get('body') or d.body, 'enabled': True}
        subject, text, html = emails.render(key, sample, journal, template=template)
        sent_to = None
        if request.data.get('send_test'):
            from django.core.mail import EmailMultiAlternatives
            from ..utils import get_from_email
            msg = EmailMultiAlternatives(subject=f'[Test] {subject}', body=text,
                                         from_email=get_from_email(), to=[request.user.email])
            msg.attach_alternative(html, 'text/html')
            try:
                msg.send()
            except Exception as e:
                raise ValidationError(f'The test email could not be sent: {e}')
            sent_to = request.user.email
        return Response({'subject': subject, 'text': text, 'html': html, 'sent_to': sent_to})
