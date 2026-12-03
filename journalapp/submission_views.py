"""
Views for the article submission workflow system.

This module contains all views related to:
- Author submissions
- Admin management of submissions
- Reviewer/Editor assignment and feedback
- Chat/messaging system
- Document extraction and publishing
"""

from django.shortcuts import redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.http import HttpResponse
from django.urls import reverse

import docx
import io
import logging

logger = logging.getLogger('journalapp')

from .models import Assignment, DocumentVersion, SubmissionLog
from .permissions import has_journal_role, WORKFLOW_ROLES
from . import emails


# ============================================================================
# Helper Functions
# ============================================================================

def log_submission_action(submission, user, action, details=None):
    """Create a log entry for a submission action"""
    SubmissionLog.objects.create(
        submission=submission,
        user=user,
        action=action,
        details=details or {}
    )


def extract_document_content(file):
    """
    Extract structured content from a Word document.
    Returns a dictionary with title, abstract, keywords, content, and citations.
    """
    try:
        doc = docx.Document(io.BytesIO(file.read()))

        # Extract all paragraphs
        paragraphs = []
        current_section = 'content'
        sections = {
            'title': '',
            'abstract': '',
            'keywords': '',
            'content': '',
            'citations': ''
        }

        for para in doc.paragraphs:
            text = para.text.strip()
            if not text:
                continue

            # Check for section headings
            lower_text = text.lower()

            # Title is usually the first non-empty paragraph with Heading style
            if not sections['title']:
                if para.style.name.startswith('Heading') or para.runs and para.runs[0].bold:
                    sections['title'] = text
                    continue
                else:
                    sections['title'] = text
                    continue

            # Detect section changes
            if lower_text in ['abstract', 'summary']:
                current_section = 'abstract'
                continue
            elif lower_text.startswith('keyword') or lower_text.startswith('key word'):
                current_section = 'keywords'
                continue
            elif lower_text in ['references', 'bibliography', 'citations', 'works cited']:
                current_section = 'citations'
                continue
            elif lower_text in ['introduction', 'background', 'methods', 'methodology',
                               'results', 'discussion', 'conclusion', 'conclusions']:
                current_section = 'content'

            # Add text to appropriate section
            if current_section == 'abstract':
                sections['abstract'] += text + '\n'
            elif current_section == 'keywords':
                # Extract keywords (usually comma or semicolon separated)
                sections['keywords'] = text
            elif current_section == 'citations':
                sections['citations'] += text + '\n'
            else:
                sections['content'] += text + '\n\n'

        # Clean up sections
        for key in sections:
            sections[key] = sections[key].strip()

        return sections

    except Exception as e:
        return {
            'error': str(e),
            'title': '',
            'abstract': '',
            'keywords': '',
            'content': '',
            'citations': ''
        }


# ============================================================================
# Author Views
# ============================================================================


# ============================================================================
# Admin Views
# ============================================================================


# ============================================================================
# Reviewer/Editor Views
# ============================================================================


# ============================================================================
# Chat/Messaging API
# ============================================================================


# ============================================================================
# Document Download
# ============================================================================

@login_required
def download_document(request, version_id):
    """Download a document version"""
    from .utils import sanitize_document_metadata, get_sanitized_filename

    version = get_object_or_404(DocumentVersion, pk=version_id)
    submission = version.submission

    # Check permission and determine if blinded review
    is_blinded = False
    assignment = None

    if not has_journal_role(request.user, submission.journal, roles=WORKFLOW_ROLES):
        if submission.author != request.user:
            # Check if user has an assignment for this submission
            assignment = submission.assignments.filter(assigned_to=request.user).first()
            if not assignment:
                messages.error(request, 'You do not have permission to download this document.')
                return redirect('dashboard')
            # Reviewers may only download review copies — never the author's
            # original upload, which can carry identifying content in the body.
            if not version.is_review_copy:
                messages.error(request, 'This document is not available for review.')
                return redirect('work_on_submission', pk=submission.pk)
            # Check if this is a blinded review
            is_blinded = assignment.blinded
        else:
            # Author downloading their own document - not blinded
            is_blinded = False
    else:
        # Admin can see everything - not blinded
        is_blinded = False

    # Get the document
    document_path = version.document.path
    filename = version.document.name.split("/")[-1]

    # If blinded review, sanitize the document
    if is_blinded:
        sanitized_doc = sanitize_document_metadata(document_path)
        if sanitized_doc:
            # Use sanitized document
            sanitized_filename = get_sanitized_filename(filename, submission.anonymized_identifier)
            response = HttpResponse(
                sanitized_doc.getvalue(),
                content_type='application/vnd.openxmlformats-officedocument.wordprocessingml.document'
            )
            response['Content-Disposition'] = f'attachment; filename="{sanitized_filename}"'
            return response
        # If sanitization failed, fall back to original (logged in utils.py)

    # Serve the original file (for author, admin, or if sanitization failed)
    response = HttpResponse(version.document, content_type='application/vnd.openxmlformats-officedocument.wordprocessingml.document')
    response['Content-Disposition'] = f'attachment; filename="{filename}"'
    return response


# ============================================================================
# Guest Reviewer Email Helper Functions
# ============================================================================

def send_guest_invitation_email(guest_reviewer, request):
    """Send the invitation (with their private link) to a guest reviewer. Raises on failure."""
    review_url = request.build_absolute_uri(
        reverse('guest_review_access', kwargs={'token': guest_reviewer.invitation_token})
    )
    expires = guest_reviewer.token_expires_at
    emails.send_templated_email('guest_invitation', [guest_reviewer.email], {
        'reviewer_name': emails.person(guest_reviewer),
        'review_url': review_url,
        'expires_on': f"{expires.day} {expires:%B %Y}" if expires else 'a later date',
    }, fail_silently=False)


def send_guest_feedback_confirmation(assignment, request):
    """Thank a guest reviewer once their review is in. Raises on failure."""
    submission = assignment.submission
    emails.send_templated_email('guest_review_thanks', [assignment.guest_reviewer.email], {
        **emails.submission_context(submission, request),
        'reviewer_name': emails.person(assignment.guest_reviewer),
        'recommendation': assignment.get_recommendation_display() if assignment.recommendation else 'none given',
    }, journal=submission.journal, fail_silently=False)


# ============================================================================
# Guest Reviewer Management Views
# ============================================================================


# ============================================================================
# Guest Review Access Views (No Login Required)
# ============================================================================


def guest_download_document(request, version_id, access_token):
    """
    Guest reviewer document download - no login required.
    Validates access via assignment token.
    """
    from .utils import sanitize_document_metadata, get_sanitized_filename

    version = get_object_or_404(DocumentVersion, pk=version_id)
    submission = version.submission

    # Validate guest has access to this submission
    assignment = get_object_or_404(
        Assignment,
        submission=submission,
        access_token=access_token,
        guest_reviewer__isnull=False
    )

    # Verify guest reviewer token is still valid
    if not assignment.guest_reviewer.is_token_valid():
        messages.error(request, 'Your access has expired. Please contact the editorial office.')
        return redirect('guest_review_access', token=assignment.guest_reviewer.invitation_token)

    # Guests, like logged-in reviewers, only ever receive review copies.
    if not version.is_review_copy:
        messages.error(request, 'This document is not available for review.')
        return redirect('guest_work_on_submission',
                        submission_id=submission.pk, access_token=access_token)

    # Get the document
    document_path = version.document.path
    filename = version.document.name.split("/")[-1]

    # Always sanitize for guest reviewers if blinded
    if assignment.blinded:
        sanitized_doc = sanitize_document_metadata(document_path)
        if sanitized_doc:
            # Use sanitized document
            sanitized_filename = get_sanitized_filename(filename, submission.anonymized_identifier)
            response = HttpResponse(
                sanitized_doc.getvalue(),
                content_type='application/vnd.openxmlformats-officedocument.wordprocessingml.document'
            )
            response['Content-Disposition'] = f'attachment; filename="{sanitized_filename}"'
            return response

    # Serve the original file if not blinded or sanitization failed
    response = HttpResponse(version.document, content_type='application/vnd.openxmlformats-officedocument.wordprocessingml.document')
    response['Content-Disposition'] = f'attachment; filename="{filename}"'
    return response


# ============================================================================
# Journal Team Management (per-journal roles)
# ============================================================================


