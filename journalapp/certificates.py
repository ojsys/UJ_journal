"""Peer-review certificates: the PDF a reviewer downloads."""
from io import BytesIO
from pathlib import Path
from unicodedata import normalize

from django.contrib.auth.decorators import login_required
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404
from django.urls import reverse
from django.utils import timezone

from .emails import long_date
from .models import Assignment, ReviewCertificate, SiteSettings


FONTS = Path(__file__).resolve().parent / 'fonts'


def _register_fonts():
    """Noto Serif: the PDF built-ins have no ọ, ẹ or ṣ, which many names here need."""
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    for name in ('NotoSerif-Regular', 'NotoSerif-Bold'):
        if name not in pdfmetrics.getRegisteredFontNames():
            pdfmetrics.registerFont(TTFont(name, str(FONTS / f'{name}.ttf')))


def _pdf(cert, verify_url):
    from reportlab.graphics import renderPDF
    from reportlab.graphics.barcode.qr import QrCodeWidget
    from reportlab.graphics.shapes import Drawing
    from reportlab.lib.colors import HexColor
    from reportlab.lib.enums import TA_CENTER
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.pdfgen import canvas
    from reportlab.platypus import Paragraph
    from xml.sax.saxutils import escape

    _register_fonts()
    journal = cert.assignment.submission.journal
    try:
        color = HexColor(journal.color)
    except (ValueError, TypeError):
        color = HexColor('#15202B')
    ink, muted = HexColor('#15202B'), HexColor('#5B6470')
    w, h = landscape(A4)
    buf = BytesIO()
    c = canvas.Canvas(buf, pagesize=(w, h))
    c.setTitle(f'Certificate of peer review {cert.code}')
    c.setAuthor(journal.name)
    c.setStrokeColor(color); c.setLineWidth(3); c.rect(28, 28, w - 56, h - 56)
    c.setLineWidth(.75); c.rect(36, 36, w - 72, h - 72)

    def para(text, y, size, font='NotoSerif-Regular', fill=ink):
        p = Paragraph(escape(normalize('NFC', text)), ParagraphStyle('p', fontName=font, fontSize=size, leading=size * 1.25,
                                                   alignment=TA_CENTER, textColor=fill))
        _, ph = p.wrap(w - 200, h)
        p.drawOn(c, 100, y - ph)
        return y - ph

    done = timezone.localtime(cert.assignment.completed_at or cert.issued_at).date()
    y = para(journal.name, h - 76, 19, 'NotoSerif-Bold', color)
    y = para('Certificate of Peer Review', y - 24, 33, 'NotoSerif-Bold')
    y = para('This certifies that', y - 26, 14, fill=muted)
    y = para(cert.reviewer_name, y - 12, 27, 'NotoSerif-Bold')
    y = para('completed a peer review for this journal on ' + long_date(done) + '.', y - 16, 14)
    para('The journal thanks the reviewer for this service to scholarship.', y - 8, 12, fill=muted)

    qr = QrCodeWidget(verify_url)
    x0, y0, x1, y1 = qr.getBounds()
    size = 82
    d = Drawing(size, size, transform=[size / (x1 - x0), 0, 0, size / (y1 - y0), 0, 0])
    d.add(qr)
    renderPDF.draw(d, c, 62, 54)
    c.setFillColor(ink); c.setFont('NotoSerif-Bold', 13); c.drawString(154, 104, f'Certificate {cert.code}')
    c.setFillColor(muted); c.setFont('NotoSerif-Regular', 10.5)
    c.drawString(154, 88, 'Check that this certificate is genuine at')
    c.drawString(154, 74, verify_url.split('?')[0])
    c.drawRightString(w - 62, 88, journal.published_by or '')
    c.drawRightString(w - 62, 74, SiteSettings.load().site_title)
    c.showPage()
    c.save()
    return buf.getvalue()


def _respond(request, assignment):
    cert = ReviewCertificate.for_assignment(assignment)
    if cert is None:
        raise Http404
    url = request.build_absolute_uri(reverse('verify_certificate')) + f'?code={cert.code}'
    resp = HttpResponse(_pdf(cert, url), content_type='application/pdf')
    resp['Content-Disposition'] = f'attachment; filename="review-certificate-{cert.code}.pdf"'
    return resp


@login_required
def review_certificate(request, pk):
    return _respond(request, get_object_or_404(
        Assignment.objects.select_related('submission__journal', 'assigned_to'), pk=pk, assigned_to=request.user))


def guest_certificate(request, submission_id, access_token):
    return _respond(request, get_object_or_404(
        Assignment.objects.select_related('submission__journal', 'guest_reviewer'),
        submission_id=submission_id, access_token=access_token, guest_reviewer__isnull=False))
