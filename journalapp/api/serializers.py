"""Serializers for the admin console API."""
import json

from django.contrib.auth import get_user_model
from django.db import transaction
from rest_framework import serializers

from ..models import Article, ArticleAuthor, EditorialBoardMember, Issue, Journal, JournalRole
from ..sanitize import clean_html

User = get_user_model()


class RichTextField(serializers.CharField):
    """Rich text from the editor: cleaned to the allowlist going in and coming out.

    Coming out cleaned means old plain-text values arrive as paragraphs, so the
    editor shows their line breaks. A value with no actual text counts as blank.
    """

    def __init__(self, **kw):
        kw.setdefault('allow_blank', True)
        kw.setdefault('trim_whitespace', True)
        self.require_text = not kw['allow_blank']
        kw['allow_blank'] = True
        super().__init__(**kw)

    def to_internal_value(self, data):
        html = clean_html(super().to_internal_value(data))
        if self.require_text and not html:
            raise serializers.ValidationError('This field is required.')
        return html

    def to_representation(self, value):
        return clean_html(value)


# --------------------------------------------------------------------- journals

class JournalSerializer(serializers.ModelSerializer):
    volume_count = serializers.IntegerField(read_only=True)
    issue_count = serializers.IntegerField(read_only=True)
    article_count = serializers.IntegerField(read_only=True)
    short_name = serializers.CharField(read_only=True)
    # Write-only: users to make Editor-in-Chief when the journal is created.
    editor_ids = serializers.ListField(
        child=serializers.IntegerField(), write_only=True, required=False
    )

    class Meta:
        model = Journal
        fields = (
            'id', 'name', 'slug', 'abbreviation', 'short_name', 'tagline',
            'issn_print', 'issn_online', 'color', 'is_active', 'order',
            'volume_count', 'issue_count', 'article_count', 'editor_ids',
        )

    def create(self, validated_data):
        editor_ids = validated_data.pop('editor_ids', [])
        with transaction.atomic():
            journal = super().create(validated_data)
            granted_by = self.context['request'].user
            for user in User.objects.filter(pk__in=editor_ids):
                JournalRole.objects.get_or_create(
                    user=user, journal=journal, role=JournalRole.ROLE_CHIEF_EDITOR,
                    defaults={'granted_by': granted_by},
                )
        return journal

    def update(self, instance, validated_data):
        validated_data.pop('editor_ids', None)
        return super().update(instance, validated_data)


# ------------------------------------------------------------- issues/articles

def article_display_status(article):
    """The status label the admin shows for an article inside an issue."""
    if article.status == 'published':
        return 'Published'
    if article.status == 'draft':
        return 'Draft'
    if not article.file:
        return 'Missing PDF'
    return 'Ready'


class ArticleAuthorSerializer(serializers.ModelSerializer):
    class Meta:
        model = ArticleAuthor
        fields = ('id', 'name', 'affiliation', 'email', 'is_corresponding', 'order')
        read_only_fields = ('id', 'order')


class ArticleSerializer(serializers.ModelSerializer):
    """An article as entered by staff into an issue.

    ``authors`` arrives as a JSON string when the request is multipart (it has
    to be, to carry the PDF), and as a plain list otherwise.
    """
    authors = ArticleAuthorSerializer(many=True, required=False)
    abstract = RichTextField(allow_blank=False)
    display_status = serializers.SerializerMethodField()
    has_pdf = serializers.SerializerMethodField()
    file_url = serializers.SerializerMethodField()
    draft = serializers.BooleanField(write_only=True, required=False, default=False)
    publication_date = serializers.DateField(write_only=True, required=False, allow_null=True)
    references = serializers.CharField(source='extracted_citations', required=False, allow_blank=True)
    proof = serializers.SerializerMethodField()

    class Meta:
        model = Article
        fields = (
            'id', 'issue', 'title', 'abstract', 'keywords', 'page_start', 'page_end',
            'doi', 'file', 'file_url', 'has_pdf', 'status', 'display_status',
            'published_at', 'authors', 'draft', 'publication_date', 'references', 'proof',
        )
        read_only_fields = ('status', 'published_at')
        extra_kwargs = {'file': {'write_only': True, 'required': False}}

    def get_display_status(self, obj):
        return article_display_status(obj)

    def get_has_pdf(self, obj):
        return bool(obj.file)

    def get_proof(self, obj):
        from .proofs import proof_state
        return proof_state(obj)

    def get_file_url(self, obj):
        return obj.file.url if obj.file else None

    def to_internal_value(self, data):
        if hasattr(data, 'getlist'):
            # Multipart: flatten to a plain dict (one value per key) and decode
            # the JSON author list. Don't .copy() — that deep-copies uploads.
            plain = {k: data.get(k) for k in data.keys()}
            if isinstance(plain.get('authors'), str):
                try:
                    plain['authors'] = json.loads(plain['authors'])
                except ValueError:
                    raise serializers.ValidationError({'authors': 'Invalid author list.'})
            data = plain
        return super().to_internal_value(data)

    def validate_file(self, f):
        if f and not f.name.lower().endswith('.pdf'):
            raise serializers.ValidationError('Upload a PDF file.')
        if f and f.size > 20 * 1024 * 1024:
            raise serializers.ValidationError('The PDF must be 20 MB or smaller.')
        return f

    def validate(self, attrs):
        if self.instance is None and not attrs.get('issue'):
            raise serializers.ValidationError({'issue': 'Choose the issue for this article.'})
        if self.instance is None and not attrs.get('authors'):
            raise serializers.ValidationError({'authors': 'Add at least one author.'})
        return attrs

    def _write_authors(self, article, authors):
        article.authors.all().delete()
        for i, a in enumerate(authors):
            ArticleAuthor.objects.create(
                article=article, order=i,
                name=a['name'], affiliation=a.get('affiliation', ''),
                email=a.get('email', ''), is_corresponding=a.get('is_corresponding', False),
            )

    def _apply_status(self, article, draft, publication_date):
        if article.status == 'published':
            return
        article.status = 'draft' if draft else 'accepted'
        if publication_date:
            from datetime import datetime, time
            from django.utils import timezone
            article.published_at = timezone.make_aware(datetime.combine(publication_date, time(9)))

    def create(self, validated_data):
        authors = validated_data.pop('authors', [])
        draft = validated_data.pop('draft', False)
        pub_date = validated_data.pop('publication_date', None)
        issue = validated_data['issue']
        with transaction.atomic():
            article = Article(
                author=self.context['request'].user, journal=issue.journal,
                content='', **validated_data,
            )
            self._apply_status(article, draft, pub_date)
            article.save()
            self._write_authors(article, authors)
        return article

    def update(self, instance, validated_data):
        authors = validated_data.pop('authors', None)
        draft = validated_data.pop('draft', instance.status == 'draft')
        pub_date = validated_data.pop('publication_date', None)
        with transaction.atomic():
            for k, v in validated_data.items():
                setattr(instance, k, v)
            if instance.issue_id:
                instance.journal = instance.issue.journal
            self._apply_status(instance, draft, pub_date)
            instance.save()
            if authors is not None:
                self._write_authors(instance, authors)
        return instance


class IssueSerializer(serializers.ModelSerializer):
    description = RichTextField(required=False)
    label = serializers.CharField(read_only=True)
    status = serializers.SerializerMethodField()
    article_count = serializers.SerializerMethodField()
    ready_count = serializers.SerializerMethodField()

    class Meta:
        model = Issue
        fields = (
            'id', 'journal', 'volume', 'number', 'year', 'title', 'description',
            'published_date', 'is_published', 'target_date', 'planned_articles',
            'label', 'status', 'article_count', 'ready_count',
        )
        read_only_fields = ('is_published', 'published_date')

    def get_status(self, obj):
        return 'Published' if obj.is_published else 'Draft'

    def get_article_count(self, obj):
        return len(obj.articles.all())

    def get_ready_count(self, obj):
        return sum(1 for a in obj.articles.all() if article_display_status(a) in ('Ready', 'Published'))

    def validate(self, attrs):
        journal = attrs.get('journal', getattr(self.instance, 'journal', None))
        volume = attrs.get('volume', getattr(self.instance, 'volume', None))
        number = attrs.get('number', getattr(self.instance, 'number', ''))
        clash = Issue.objects.filter(journal=journal, volume=volume, number=number)
        if self.instance:
            clash = clash.exclude(pk=self.instance.pk)
        if clash.exists():
            raise serializers.ValidationError(
                f'Volume {volume}, Issue {number} already exists for this journal.'
            )
        return attrs

    def create(self, validated_data):
        # New issues start as drafts; publishing is its own action.
        validated_data['is_published'] = False
        validated_data['uploaded_by'] = self.context['request'].user
        return super().create(validated_data)


class IssueDetailSerializer(IssueSerializer):
    articles = serializers.SerializerMethodField()

    class Meta(IssueSerializer.Meta):
        fields = IssueSerializer.Meta.fields + ('articles',)

    def get_articles(self, obj):
        qs = sorted(obj.articles.all(), key=lambda a: (_page_key(a.page_start), a.pk))
        return ArticleSerializer(qs, many=True, context=self.context).data


def _page_key(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return 10 ** 6


# ------------------------------------------------------------------ users/roles

class RoleSerializer(serializers.ModelSerializer):
    journal_short = serializers.CharField(source='journal.short_name', read_only=True)
    role_label = serializers.CharField(source='get_role_display', read_only=True)

    class Meta:
        model = JournalRole
        fields = ('journal', 'journal_short', 'role', 'role_label')


class UserSerializer(serializers.ModelSerializer):
    name = serializers.SerializerMethodField()
    is_super_admin = serializers.SerializerMethodField()
    is_owner = serializers.BooleanField(source='is_superuser', read_only=True)
    roles = RoleSerializer(source='journal_roles', many=True, read_only=True)
    status = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = (
            'id', 'email', 'first_name', 'last_name', 'name', 'is_super_admin', 'is_owner',
            'is_active', 'status', 'last_login', 'date_joined', 'roles',
        )

    def get_name(self, obj):
        return obj.get_full_name() or obj.email

    def get_is_super_admin(self, obj):
        return bool(obj.is_staff or obj.is_superuser)

    def get_status(self, obj):
        if not obj.is_active:
            return 'Deactivated'
        if obj.last_login is None and not obj.has_usable_password():
            return 'Invited'
        return 'Active'


class UserRolesUpdateSerializer(serializers.Serializer):
    """Replace a user's super-admin flag and full set of journal roles."""
    is_super_admin = serializers.BooleanField()
    roles = RoleSerializer(many=True)

    def validate_roles(self, roles):
        valid = {c for c, _ in JournalRole.ROLE_CHOICES}
        for r in roles:
            if r['role'] not in valid:
                raise serializers.ValidationError(f"Unknown role {r['role']!r}.")
        return roles


class InviteSerializer(serializers.Serializer):
    email = serializers.EmailField()
    first_name = serializers.CharField(max_length=30, required=False, allow_blank=True)
    last_name = serializers.CharField(max_length=30, required=False, allow_blank=True)

    def validate_email(self, email):
        email = User.objects.normalize_email(email)
        if User.objects.filter(email__iexact=email).exists():
            raise serializers.ValidationError('A user with this email already exists.')
        return email


# ------------------------------------------------------------ editorial board


#: Board roles that carry an admin role when the member is linked to an account.
BOARD_TO_JOURNAL_ROLE = {
    EditorialBoardMember.ROLE_EDITOR_IN_CHIEF: JournalRole.ROLE_CHIEF_EDITOR,
    EditorialBoardMember.ROLE_MANAGING_EDITOR: JournalRole.ROLE_MANAGING_EDITOR,
    EditorialBoardMember.ROLE_ASSOCIATE_EDITOR: JournalRole.ROLE_EDITOR,
}

#: Default wording for ``position`` when staff leave it blank.
BOARD_POSITION_DEFAULT = {
    EditorialBoardMember.ROLE_EDITOR_IN_CHIEF: 'Editor-in-Chief',
    EditorialBoardMember.ROLE_MANAGING_EDITOR: 'Managing Editor',
    EditorialBoardMember.ROLE_ASSOCIATE_EDITOR: 'Associate Editor',
    EditorialBoardMember.ROLE_MEMBER: 'Member',
    EditorialBoardMember.ROLE_CONSULTANT: 'Editorial Consultant',
    EditorialBoardMember.ROLE_ADVISORY: 'Advisory Board Member',
    EditorialBoardMember.ROLE_ASSISTANT: 'Editorial Assistant',
}


class BoardMemberSerializer(serializers.ModelSerializer):
    bio = RichTextField(required=False)
    display_name = serializers.CharField(read_only=True)
    initials = serializers.CharField(read_only=True)
    photo_url = serializers.SerializerMethodField()
    user_name = serializers.SerializerMethodField()
    user_email = serializers.SerializerMethodField()
    grants_role = serializers.SerializerMethodField()
    remove_photo = serializers.BooleanField(write_only=True, required=False, default=False)
    position = serializers.CharField(max_length=120, required=False, allow_blank=True)
    # Accept a pasted https://orcid.org/... link; validate_orcid trims it to the iD.
    orcid = serializers.CharField(max_length=60, required=False, allow_blank=True)

    class Meta:
        model = EditorialBoardMember
        fields = (
            'id', 'journal', 'board_role', 'title', 'name', 'display_name', 'initials',
            'position', 'affiliation', 'country', 'orcid', 'email', 'bio',
            'photo', 'photo_url', 'remove_photo', 'user', 'user_name', 'user_email',
            'grants_role', 'order', 'is_active',
        )
        read_only_fields = ('order',)
        extra_kwargs = {'photo': {'write_only': True, 'required': False}}

    def get_photo_url(self, obj):
        return obj.photo.url if obj.photo else None

    def get_user_name(self, obj):
        return (obj.user.get_full_name() or obj.user.email) if obj.user_id else None

    def get_user_email(self, obj):
        return obj.user.email if obj.user_id else None

    def get_grants_role(self, obj):
        code = BOARD_TO_JOURNAL_ROLE.get(obj.board_role)
        return dict(JournalRole.ROLE_CHOICES)[code] if code else None

    def to_internal_value(self, data):
        if hasattr(data, 'getlist'):
            data = {k: data.get(k) for k in data.keys()}
            if data.get('user') in ('', 'null'):
                data['user'] = None
        return super().to_internal_value(data)

    def validate_orcid(self, value):
        import re
        value = value.strip().replace('https://orcid.org/', '')
        if value and not re.fullmatch(r'\d{4}-\d{4}-\d{4}-\d{3}[\dX]', value):
            raise serializers.ValidationError('Use the form 0000-0000-0000-0000.')
        return value

    def validate_photo(self, f):
        if f and f.size > 5 * 1024 * 1024:
            raise serializers.ValidationError('The photo must be 5 MB or smaller.')
        return f

    def _finish(self, member, remove_photo):
        if remove_photo and member.photo:
            member.photo.delete(save=False)
            member.photo = None
        if not member.position:
            member.position = BOARD_POSITION_DEFAULT.get(member.board_role, '')
        member.save()
        # Linking an account gives the person the matching admin role on this
        # journal. Unlinking never revokes: roles are managed in Users & roles.
        code = BOARD_TO_JOURNAL_ROLE.get(member.board_role)
        if member.user_id and code:
            JournalRole.objects.get_or_create(
                user=member.user, journal=member.journal, role=code,
                defaults={'granted_by': self.context['request'].user},
            )
        return member

    def create(self, validated_data):
        remove = validated_data.pop('remove_photo', False)
        journal, role = validated_data['journal'], validated_data.get('board_role')
        last = journal.board_members.filter(board_role=role).order_by('-order').first()
        member = EditorialBoardMember(order=(last.order + 1) if last else 0, **validated_data)
        return self._finish(member, remove)

    def update(self, instance, validated_data):
        remove = validated_data.pop('remove_photo', False)
        validated_data.pop('journal', None)  # members don't move between journals
        for k, v in validated_data.items():
            setattr(instance, k, v)
        return self._finish(instance, remove)
