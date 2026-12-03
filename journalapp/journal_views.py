"""
The public face of a single journal.

Every view here resolves a journal by its slug and renders one part of that
journal's own site: home, editorial board, issues, an issue's table of contents,
a policy page. The portal used to expose journals only as a flat list under a
department, which could not distinguish two journals of the same department;
these views give each journal a self-contained home instead.

Nothing here requires a login — this is what a visitor sees.
"""
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse

from .models import Journal


def _get_journal(slug):
    """A published journal by slug, or 404. Inactive journals are hidden."""
    return get_object_or_404(Journal, slug=slug, is_active=True)


# ---------------------------------------------------------------------------
# Journal landing pages
# ---------------------------------------------------------------------------


def journal_legacy_redirect(request, pk):
    """Permanent redirect from the old ``/journals/<pk>/`` links to the slug URL."""
    journal = get_object_or_404(Journal, pk=pk)
    return redirect('journal_home', slug=journal.slug, permanent=True)


# ---------------------------------------------------------------------------
# Editorial board
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# Issues (previous editions)
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# Policy / guide pages
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# Submission entry point
# ---------------------------------------------------------------------------

def journal_submit(request, slug):
    """Send an author into the submission form with this journal pre-selected.

    The submission flow itself is unchanged (see ``submission_views.submission_create``);
    this only carries the journal choice across, so "Submit to JJEL" lands on a
    form that already knows which journal is meant.
    """
    journal = _get_journal(slug)
    target = f"{reverse('submission_create')}?journal={journal.pk}"
    if not request.user.is_authenticated:
        return redirect(f"{reverse('login')}?next={target}")
    return redirect(target)
