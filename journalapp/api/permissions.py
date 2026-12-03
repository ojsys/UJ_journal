"""DRF permission classes built on ``journalapp.permissions``."""
from rest_framework.permissions import BasePermission

from ..permissions import ANY_ROLE, has_journal_role, is_site_admin, journals_for


class IsSiteAdmin(BasePermission):
    """Super admins only (``is_staff`` or ``is_superuser``)."""
    message = "Only super admins can do this."

    def has_permission(self, request, view):
        return is_site_admin(request.user)


class IsJournalStaff(BasePermission):
    """Any editorial role on at least one journal (or a site admin).

    Object-level checks narrow this to the object's own journal, using the
    view's ``journal_roles`` (default: any editorial role) and
    ``get_journal_for(obj)``.
    """
    message = "You do not have an editorial role on this journal."

    def has_permission(self, request, view):
        user = request.user
        if not (user and user.is_authenticated):
            return False
        roles = getattr(view, 'journal_roles', None) or ANY_ROLE
        return is_site_admin(user) or journals_for(user, roles=roles).exists()

    def has_object_permission(self, request, view, obj):
        roles = getattr(view, 'journal_roles', None) or ANY_ROLE
        journal = view.get_journal_for(obj)
        return has_journal_role(request.user, journal, roles=roles)
