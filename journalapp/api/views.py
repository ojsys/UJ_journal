"""API views for the admin console."""
from collections import OrderedDict

from django.contrib.auth import get_user_model
from django.contrib.auth.forms import PasswordResetForm
from django.db import transaction
from django.db.models import Count, Prefetch, Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.views.decorators.csrf import ensure_csrf_cookie
from django.utils.decorators import method_decorator
from rest_framework import generics, status
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from ..models import Article, EditorialBoardMember, Issue, Journal, JournalRole
from ..permissions import (
    ANY_ROLE, CONTENT_ROLES, PRODUCTION_ROLES, has_journal_role, is_site_admin,
    journals_for, roles_on,
)
from .permissions import IsJournalStaff, IsSiteAdmin
from .serializers import (
    ArticleSerializer, BoardMemberSerializer, InviteSerializer, IssueDetailSerializer, IssueSerializer,
    JournalSerializer, UserRolesUpdateSerializer, UserSerializer,
    article_display_status,
)

User = get_user_model()


# ------------------------------------------------------------------------ me

@method_decorator(ensure_csrf_cookie, name='get')
class MeView(APIView):
    """Who is signed in, and what they may do. Also sets the CSRF cookie."""
    permission_classes = ()

    def get(self, request):
        user = request.user
        if not user.is_authenticated:
            return Response({'authenticated': False})
        journals = journals_for(user)
        return Response({
            'authenticated': True,
            'id': user.pk,
            'email': user.email,
            'name': user.get_full_name() or user.email,
            'first_name': user.first_name,
            'is_super_admin': is_site_admin(user),
            'journals': [
                {'id': j.pk, 'short_name': j.short_name, 'roles': roles_on(user, j)}
                for j in journals
            ],
        })


# ------------------------------------------------------------------ journals

def _journal_queryset():
    return Journal.objects.annotate(
        volume_count=Count('issues__volume', distinct=True),
        issue_count=Count('issues', distinct=True),
        article_count=Count('articles', distinct=True),
    )


class JournalListCreate(generics.ListCreateAPIView):
    serializer_class = JournalSerializer
    permission_classes = (IsAuthenticated, IsJournalStaff)

    def get_queryset(self):
        return _journal_queryset().filter(
            pk__in=journals_for(self.request.user).values('pk')
        )

    def perform_create(self, serializer):
        if not is_site_admin(self.request.user):
            raise PermissionDenied("Only super admins can add journals.")
        serializer.save()


class JournalDetail(generics.RetrieveUpdateAPIView):
    serializer_class = JournalSerializer
    permission_classes = (IsAuthenticated, IsJournalStaff)

    @property
    def journal_roles(self):
        return ANY_ROLE if self.request.method == 'GET' else CONTENT_ROLES

    def get_queryset(self):
        return _journal_queryset()

    def get_journal_for(self, obj):
        return obj


class JournalVolumes(APIView):
    """A journal's volumes, newest first, each with its issues."""
    permission_classes = (IsAuthenticated, IsJournalStaff)

    def get(self, request, pk):
        journal = get_object_or_404(Journal, pk=pk)
        if not has_journal_role(request.user, journal):
            raise PermissionDenied()
        issues = journal.issues.prefetch_related('articles').all()
        volumes = OrderedDict()
        for issue in sorted(issues, key=lambda i: (_num(i.volume), _num(i.number)), reverse=True):
            v = volumes.setdefault(issue.volume, {'volume': issue.volume, 'year': issue.year, 'issues': []})
            v['issues'].append(IssueSerializer(issue).data)
        return Response(list(volumes.values()))


def _num(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return -1


# -------------------------------------------------------------------- issues

class IssueCreate(generics.CreateAPIView):
    serializer_class = IssueSerializer
    permission_classes = (IsAuthenticated, IsJournalStaff)
    journal_roles = PRODUCTION_ROLES

    def perform_create(self, serializer):
        journal = serializer.validated_data['journal']
        if not has_journal_role(self.request.user, journal, roles=PRODUCTION_ROLES):
            raise PermissionDenied("You cannot add issues to this journal.")
        serializer.save()


class IssueDetail(generics.RetrieveUpdateDestroyAPIView):
    permission_classes = (IsAuthenticated, IsJournalStaff)
    journal_roles = PRODUCTION_ROLES

    def get_serializer_class(self):
        return IssueDetailSerializer if self.request.method == 'GET' else IssueSerializer

    def get_queryset(self):
        return Issue.objects.select_related('journal').prefetch_related(
            Prefetch('articles', queryset=Article.objects.prefetch_related('authors'))
        )

    def get_journal_for(self, obj):
        return obj.journal

    def perform_update(self, serializer):
        new_journal = serializer.validated_data.get('journal')
        if new_journal and not has_journal_role(self.request.user, new_journal, roles=PRODUCTION_ROLES):
            raise PermissionDenied("You cannot move issues to that journal.")
        serializer.save()

    def perform_destroy(self, instance):
        if instance.is_published:
            raise ValidationError("A published issue can't be deleted. Unpublish it first.")
        instance.delete()


class IssuePublish(APIView):
    """Publish a draft issue and every article in it.

    Refuses while any article is still a draft or has no PDF, so a reader never
    lands on a table of contents with dead links.
    """
    permission_classes = (IsAuthenticated, IsJournalStaff)
    journal_roles = PRODUCTION_ROLES

    def post(self, request, pk):
        issue = get_object_or_404(Issue.objects.prefetch_related('articles'), pk=pk)
        if not has_journal_role(request.user, issue.journal, roles=PRODUCTION_ROLES):
            raise PermissionDenied()
        articles = list(issue.articles.all())
        if not articles:
            raise ValidationError("Add at least one article before publishing.")
        blocking = [a for a in articles if article_display_status(a) in ('Draft', 'Missing PDF')]
        if blocking:
            raise ValidationError(
                f"{len(blocking)} article(s) are drafts or missing a PDF: "
                + "; ".join(a.title for a in blocking[:3])
            )
        from .proofs import publish_blockers
        waiting = publish_blockers(articles)
        if waiting:
            raise ValidationError(
                f"{len(waiting)} article(s) are waiting for the author to approve the proof: "
                + "; ".join(a.title for a in waiting[:3])
            )
        now = timezone.now()
        newly = []
        # A date set beforehand means a back issue being added: old news, so no emails.
        news = [a for a in articles if a.status != 'published' and not a.published_at]
        with transaction.atomic():
            for a in articles:
                if a.status != 'published':
                    a.status = 'published'
                    a.published_at = a.published_at or now
                    a.save(update_fields=['status', 'published_at'])
                    newly.append(a)
            issue.is_published = True
            issue.published_date = issue.published_date or timezone.localdate()
            issue.save(update_fields=['is_published', 'published_date'])
        _announce_published(request, issue, news)
        from .submissions import mark_published
        mark_published(newly, request.user)
        return Response(IssueDetailSerializer(issue, context={'request': request}).data)


def _announce_published(request, issue, articles):
    """Email each newly published article's corresponding author(s)."""
    from django.urls import reverse
    from .. import emails
    label = f", Vol. {issue.volume}" + (f", No. {issue.number}" if issue.number else '')
    for a in articles:
        contacts = [(x.name, x.email) for x in a.authors.all() if x.is_corresponding and x.email]
        if not contacts and a.author_id:
            contacts = [(emails.person(a.author), a.author.email)]
        for name, email in contacts:
            emails.send_templated_email('article_published', [email], {
                'author_name': name, 'article_title': a.title, 'issue_label': label,
                'article_url': request.build_absolute_uri(reverse('article_detail', args=[a.pk])),
            }, journal=issue.journal)


class IssueUnpublish(APIView):
    permission_classes = (IsAuthenticated, IsJournalStaff)
    journal_roles = PRODUCTION_ROLES

    def post(self, request, pk):
        issue = get_object_or_404(Issue, pk=pk)
        if not has_journal_role(request.user, issue.journal, roles=PRODUCTION_ROLES):
            raise PermissionDenied()
        issue.is_published = False
        issue.save(update_fields=['is_published'])
        return Response(IssueSerializer(issue).data)


# ------------------------------------------------------------------ articles

class ArticleCreate(generics.CreateAPIView):
    serializer_class = ArticleSerializer
    permission_classes = (IsAuthenticated, IsJournalStaff)
    journal_roles = PRODUCTION_ROLES

    ARTICLE_FILTERS = {
        'published': Q(status='published'),
        'ready': ~Q(status__in=('published', 'draft')) & ~Q(file='') & Q(file__isnull=False),
        'missing_pdf': ~Q(status__in=('published', 'draft')) & (Q(file='') | Q(file__isnull=True)),
        'draft': Q(status='draft'),
        'no_issue': Q(issue__isnull=True),
    }

    def get(self, request):
        """Every article across the editor's journals: search, filter, page."""
        from django.core.paginator import Paginator
        from django.db.models import Sum
        from ..models import ArticleMetric
        journals = journals_for(request.user, roles=PRODUCTION_ROLES)
        scope = Q(journal__in=journals) | Q(issue__journal__in=journals)
        jid = request.query_params.get('journal')
        if jid and jid != 'all':
            scope &= Q(journal_id=jid) | Q(issue__journal_id=jid)
        q = request.query_params.get('q', '').strip()
        if q:
            scope &= (Q(title__icontains=q) | Q(keywords__icontains=q) | Q(doi__icontains=q)
                      | Q(authors__name__icontains=q))
        # Resolve the joins to ids first so the metric sums below aren't multiplied.
        base = Article.objects.filter(pk__in=Article.objects.filter(scope).values('pk'))
        counts = {k: base.filter(f).count() for k, f in self.ARTICLE_FILTERS.items()}
        counts['all'] = base.count()
        f = self.ARTICLE_FILTERS.get(request.query_params.get('status', 'all'))
        qs = base.filter(f) if f is not None else base
        qs = (qs.select_related('journal', 'issue__journal').prefetch_related('authors')
              .annotate(views=Sum('metrics__count', filter=Q(metrics__kind=ArticleMetric.KIND_VIEW)),
                        downloads=Sum('metrics__count', filter=Q(metrics__kind=ArticleMetric.KIND_DOWNLOAD)))
              .order_by('-published_at', '-created_at', '-pk'))
        page = Paginator(qs, 30).get_page(request.query_params.get('page'))
        rows = []
        for a in page.object_list:
            j = a.issue.journal if a.issue_id else a.journal
            rows.append({
                'id': a.pk, 'title': a.title,
                'authors': [x.name for x in a.authors.all()] or [a.author.get_full_name() or a.author.email],
                'journal': {'id': j.pk, 'short_name': j.short_name, 'color': j.color} if j else None,
                'issue': ({'id': a.issue_id, 'label': f"Vol. {a.issue.volume}"
                           + (f", No. {a.issue.number}" if a.issue.number else '') + f" ({a.issue.year})"}
                          if a.issue_id else None),
                'pages': a.page_numbers, 'doi': a.doi,
                'display_status': article_display_status(a),
                'published_at': a.published_at,
                'views': a.views or 0, 'downloads': a.downloads or 0,
            })
        return Response({'results': rows, 'counts': counts, 'page': page.number,
                         'pages': page.paginator.num_pages, 'total': page.paginator.count})

    def perform_create(self, serializer):
        issue = serializer.validated_data['issue']
        if not has_journal_role(self.request.user, issue.journal, roles=PRODUCTION_ROLES):
            raise PermissionDenied("You cannot add articles to this journal.")
        serializer.save()


class ArticleDetail(generics.RetrieveUpdateDestroyAPIView):
    serializer_class = ArticleSerializer
    permission_classes = (IsAuthenticated, IsJournalStaff)
    journal_roles = PRODUCTION_ROLES

    def get_queryset(self):
        return Article.objects.select_related('journal', 'issue').prefetch_related('authors')

    def get_journal_for(self, obj):
        return obj.issue.journal if obj.issue_id else obj.journal

    def perform_update(self, serializer):
        new_issue = serializer.validated_data.get('issue')
        if new_issue and not has_journal_role(self.request.user, new_issue.journal, roles=PRODUCTION_ROLES):
            raise PermissionDenied("You cannot move articles to that journal.")
        serializer.save()

    def perform_destroy(self, instance):
        if instance.status == 'published':
            raise ValidationError("A published article can't be deleted.")
        instance.delete()


# --------------------------------------------------------------------- users

class UserList(generics.ListAPIView):
    """All accounts. Super admins see everyone; journal staff may search users
    (to pick editors) but get only id, name and email."""
    serializer_class = UserSerializer
    permission_classes = (IsAuthenticated, IsJournalStaff)

    def get_queryset(self):
        qs = User.objects.prefetch_related('journal_roles__journal').order_by('first_name', 'last_name', 'email')
        q = self.request.query_params.get('q', '').strip()
        if q:
            qs = qs.filter(
                Q(email__icontains=q) | Q(first_name__icontains=q) | Q(last_name__icontains=q)
            )
        role = self.request.query_params.get('role', '')
        if role == 'super_admin':
            qs = qs.filter(Q(is_staff=True) | Q(is_superuser=True))
        elif role == 'author':
            qs = qs.filter(journal_roles__isnull=True, is_staff=False, is_superuser=False)
        elif role:
            qs = qs.filter(journal_roles__role=role)
        return qs.distinct()

    def list(self, request, *args, **kwargs):
        if is_site_admin(request.user):
            return super().list(request, *args, **kwargs)
        users = self.get_queryset()[:20]
        return Response([
            {'id': u.pk, 'name': u.get_full_name() or u.email, 'email': u.email}
            for u in users
        ])


class UserDetail(generics.RetrieveAPIView):
    serializer_class = UserSerializer
    permission_classes = (IsAuthenticated, IsSiteAdmin)
    queryset = User.objects.prefetch_related('journal_roles__journal')


def _protect_owner(request, user):
    """Site owners (superusers) run the Django admin; console admins can't change them."""
    if user.is_superuser and not request.user.is_superuser:
        raise PermissionDenied('Only a site owner can change another owner’s account.')


class UserRolesUpdate(APIView):
    permission_classes = (IsAuthenticated, IsSiteAdmin)

    def put(self, request, pk):
        user = get_object_or_404(User, pk=pk)
        ser = UserRolesUpdateSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        data = ser.validated_data
        if user == request.user and not data['is_super_admin']:
            raise ValidationError("You can't remove your own super admin access.")
        _protect_owner(request, user)
        if user.is_superuser and not data['is_super_admin']:
            raise ValidationError('This is a site owner. Remove owner access in the Django admin first.')
        wanted = {(r['journal'].pk, r['role']) for r in data['roles']}
        with transaction.atomic():
            user.is_staff = data['is_super_admin']      # the console only; never the Django admin
            user.save(update_fields=['is_staff'])
            existing = {(r.journal_id, r.role): r for r in user.journal_roles.all()}
            for key, role in existing.items():
                if key not in wanted:
                    role.delete()
            for journal_id, code in wanted - existing.keys():
                JournalRole.objects.create(
                    user=user, journal_id=journal_id, role=code, granted_by=request.user
                )
        user = User.objects.prefetch_related('journal_roles__journal').get(pk=pk)
        return Response(UserSerializer(user).data)


def _send_password_email(request, user):
    """Email a set-password link using the site's existing reset templates."""
    form = PasswordResetForm({'email': user.email})
    if form.is_valid():
        form.save(request=request, use_https=request.is_secure())


class UserInvite(APIView):
    permission_classes = (IsAuthenticated, IsSiteAdmin)

    def post(self, request):
        ser = InviteSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        user = User.objects.create_user(
            email=ser.validated_data['email'], password=None,
            first_name=ser.validated_data.get('first_name', ''),
            last_name=ser.validated_data.get('last_name', ''),
        )
        user.set_unusable_password()
        user.save()
        # Django's reset form skips users without a usable password, so build
        # the link directly for invitees.
        _send_invite_email(request, user)
        return Response(UserSerializer(user).data, status=status.HTTP_201_CREATED)


def _send_invite_email(request, user):
    from django.contrib.auth.tokens import default_token_generator
    from django.urls import reverse
    from django.utils.encoding import force_bytes
    from django.utils.http import urlsafe_base64_encode

    uid = urlsafe_base64_encode(force_bytes(user.pk))
    token = default_token_generator.make_token(user)
    link = request.build_absolute_uri(
        reverse('password_reset_confirm', kwargs={'uidb64': uid, 'token': token})
    )
    from .. import emails
    emails.send_templated_email('account_invite', [user.email], {
        'user_name': user.first_name or user.email, 'set_password_url': link,
    })


class UserResetPassword(APIView):
    permission_classes = (IsAuthenticated, IsSiteAdmin)

    def post(self, request, pk):
        user = get_object_or_404(User, pk=pk)
        if user.has_usable_password():
            _send_password_email(request, user)
        else:
            _send_invite_email(request, user)
        return Response({'sent': True})


class UserSetActive(APIView):
    permission_classes = (IsAuthenticated, IsSiteAdmin)

    def post(self, request, pk):
        user = get_object_or_404(User, pk=pk)
        active = bool(request.data.get('is_active'))
        _protect_owner(request, user)
        if user == request.user and not active:
            raise ValidationError("You can't deactivate your own account.")
        user.is_active = active
        user.save(update_fields=['is_active'])
        user = User.objects.prefetch_related('journal_roles__journal').get(pk=pk)
        return Response(UserSerializer(user).data)


class RoleChoices(APIView):
    permission_classes = (IsAuthenticated,)

    def get(self, request):
        help_text = {
            JournalRole.ROLE_CHIEF_EDITOR: 'Final decisions, issues, board',
            JournalRole.ROLE_EDITOR: 'Assigned submissions, invites reviewers',
            JournalRole.ROLE_MANAGING_EDITOR: 'Issues, articles, production, payments',
            JournalRole.ROLE_REVIEWER: 'Invited manuscripts only',
        }
        return Response([
            {'code': c, 'label': label, 'help': help_text[c]}
            for c, label in JournalRole.ROLE_CHOICES
        ])


# ------------------------------------------------------------ editorial board



class JournalBoard(APIView):
    """A journal's board as ordered groups, including empty ones."""
    permission_classes = (IsAuthenticated, IsJournalStaff)

    def get(self, request, pk):
        journal = get_object_or_404(Journal, pk=pk)
        if not has_journal_role(request.user, journal):
            raise PermissionDenied()
        members = journal.board_members.select_related('user').order_by('order', 'name')
        ser = BoardMemberSerializer(members, many=True, context={'request': request})
        groups = [
            {'role': code, 'label': label, 'members': [m for m in ser.data if m['board_role'] == code]}
            for code, label in EditorialBoardMember.BOARD_ROLE_CHOICES
        ]
        return Response({'can_edit': has_journal_role(request.user, journal, roles=CONTENT_ROLES),
                         'groups': groups})


class JournalBoardReorder(APIView):
    """Set the order of one group's members: ``{"role": ..., "ids": [...]}``."""
    permission_classes = (IsAuthenticated, IsJournalStaff)

    def post(self, request, pk):
        journal = get_object_or_404(Journal, pk=pk)
        if not has_journal_role(request.user, journal, roles=CONTENT_ROLES):
            raise PermissionDenied()
        ids = request.data.get('ids') or []
        members = {m.pk: m for m in journal.board_members.filter(pk__in=ids)}
        if len(members) != len(ids):
            raise ValidationError('Some members are not on this journal’s board.')
        with transaction.atomic():
            for i, mid in enumerate(ids):
                EditorialBoardMember.objects.filter(pk=mid).update(order=i)
        return Response({'ok': True})


class BoardMemberCreate(generics.CreateAPIView):
    serializer_class = BoardMemberSerializer
    permission_classes = (IsAuthenticated, IsJournalStaff)
    journal_roles = CONTENT_ROLES

    def perform_create(self, serializer):
        journal = serializer.validated_data['journal']
        if not has_journal_role(self.request.user, journal, roles=CONTENT_ROLES):
            raise PermissionDenied("Only the Editor-in-Chief can edit this board.")
        serializer.save()


class BoardMemberDetail(generics.RetrieveUpdateDestroyAPIView):
    serializer_class = BoardMemberSerializer
    permission_classes = (IsAuthenticated, IsJournalStaff)
    journal_roles = CONTENT_ROLES
    queryset = EditorialBoardMember.objects.select_related('journal', 'user')

    def get_journal_for(self, obj):
        return obj.journal

    def perform_destroy(self, instance):
        if instance.photo:
            instance.photo.delete(save=False)
        instance.delete()
