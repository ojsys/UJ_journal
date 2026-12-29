"""Console API for a journal's own content, and the home page hero slides.

Replaces the old ``/manage/journals/<pk>/...`` pages: the journal's public
profile (about text, logo, cover), its policy pages, its guidelines (stored as
``Rubric``), the submission checklist, and its editorial team. All of it is
the Editor-in-Chief's to edit (``CONTENT_ROLES``); site admins can do anything.
"""
from django.db import transaction
from django.db.models import ProtectedError
from django.shortcuts import get_object_or_404
from django.utils.text import slugify
from rest_framework import serializers, status
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from django.contrib.auth import get_user_model

from ..models import ChecklistItem, HeroSlide, IndexingService, Journal, JournalPage, JournalRole, Rubric
from ..permissions import CONTENT_ROLES, has_journal_role
from ..sanitize import clean_html
from .permissions import IsJournalStaff, IsSiteAdmin
from .serializers import RichTextField

User = get_user_model()

IMAGE_MAX = 5 * 1024 * 1024
IMAGE_TYPES = ('image/jpeg', 'image/png', 'image/webp', 'image/gif', 'image/svg+xml')


def _url(f):
    try:
        return f.url if f else None
    except ValueError:
        return None


def _check_image(f, field):
    if f.size > IMAGE_MAX:
        raise ValidationError({field: 'The image must be 5 MB or smaller.'})
    if getattr(f, 'content_type', '') not in IMAGE_TYPES:
        raise ValidationError({field: 'Use a JPEG, PNG, WebP, GIF or SVG image.'})


def _bool(v):
    return str(v).lower() in ('1', 'true', 'on', 'yes')


def _journal(request, pk):
    j = get_object_or_404(Journal, pk=pk)
    if not has_journal_role(request.user, j, roles=CONTENT_ROLES):
        raise PermissionDenied('Only the Editor-in-Chief can edit this journal’s content.')
    return j


# ----------------------------------------------------------------- serializers

class PageSerializer(serializers.ModelSerializer):
    content = RichTextField(allow_blank=False)
    slug = serializers.SlugField(max_length=80, required=False, allow_blank=True)

    class Meta:
        model = JournalPage
        fields = ('id', 'title', 'slug', 'content', 'order', 'show_in_nav', 'is_published', 'updated_at')
        read_only_fields = ('updated_at',)

    def validate(self, attrs):
        journal = self.context['journal']
        if 'slug' in attrs or not self.instance:
            slug = slugify(attrs.get('slug') or attrs.get('title') or (self.instance and self.instance.title) or '')[:80]
            if not slug:
                raise ValidationError({'slug': 'Give the page a title or web address.'})
            clash = JournalPage.objects.filter(journal=journal, slug=slug)
            if self.instance:
                clash = clash.exclude(pk=self.instance.pk)
            if clash.exists():
                raise ValidationError({'slug': 'Another page of this journal already uses that address.'})
            attrs['slug'] = slug
        return attrs


class GuidelineSerializer(serializers.ModelSerializer):
    content = RichTextField(allow_blank=False)

    class Meta:
        model = Rubric
        fields = ('id', 'title', 'content', 'order')


class ChecklistSerializer(serializers.ModelSerializer):
    responses = serializers.SerializerMethodField()

    class Meta:
        model = ChecklistItem
        fields = ('id', 'text', 'help_text', 'required', 'is_active', 'order', 'responses')

    def get_responses(self, obj):
        return obj.responses.count()


def _team(journal):
    roles = (JournalRole.objects.filter(journal=journal).select_related('user')
             .order_by('role', 'user__first_name', 'user__email'))
    return [{'id': r.pk, 'role': r.role, 'role_label': r.get_role_display(),
             'user': {'id': r.user_id, 'name': r.user.get_full_name() or r.user.email, 'email': r.user.email}}
            for r in roles]


def _profile(journal):
    return {
        'about': clean_html(journal.about), 'description': clean_html(journal.description),
        'published_by': journal.published_by, 'contact_email': journal.contact_email,
        'logo': _url(journal.logo), 'cover_image': _url(journal.cover_image),
    }


# ----------------------------------------------------------------------- views

class JournalContent(APIView):
    """Everything on the console's journal page in one read; PATCH the profile."""
    permission_classes = (IsAuthenticated, IsJournalStaff)

    def get(self, request, pk):
        j = _journal(request, pk)
        ctx = {'journal': j}
        return Response({
            'id': j.pk, 'name': j.name, 'short_name': j.short_name, 'slug': j.slug, 'color': j.color,
            'profile': _profile(j),
            'pages': PageSerializer(j.pages.order_by('order', 'title'), many=True, context=ctx).data,
            'guidelines': GuidelineSerializer(j.rubrics.order_by('order', 'id'), many=True).data,
            'checklist': ChecklistSerializer(j.checklist_items.order_by('order', 'id'), many=True).data,
            'team': _team(j),
        })

    def patch(self, request, pk):
        j = _journal(request, pk)
        d = request.data
        errors = {}
        for f in ('about', 'description'):
            if f in d:
                setattr(j, f, clean_html(d[f]))
        if 'published_by' in d:
            j.published_by = str(d['published_by'])[:255]
        if 'contact_email' in d:
            email = str(d['contact_email']).strip()
            try:
                serializers.EmailField(allow_blank=True).run_validation(email)
                j.contact_email = email
            except ValidationError:
                errors['contact_email'] = 'Enter a valid email address.'
        if errors:
            raise ValidationError(errors)
        for field in ('logo', 'cover_image'):
            f = request.FILES.get(field)
            if f:
                _check_image(f, field)
                old = getattr(j, field)
                if old:
                    old.delete(save=False)
                setattr(j, field, f)
            elif _bool(d.get(f'remove_{field}', '')) and getattr(j, field):
                getattr(j, field).delete(save=False)
                setattr(j, field, None)
        j.save()
        return Response(_profile(j))


class _ItemsBase(APIView):
    """Create (POST on the journal) and edit/delete (one item) for a content list."""
    permission_classes = (IsAuthenticated, IsJournalStaff)
    model = None
    serializer_class = None
    related = None

    def _ser(self, journal, *args, **kw):
        return self.serializer_class(*args, context={'journal': journal}, **kw)

    def _rows(self, journal):
        return self._ser(journal, getattr(journal, self.related).order_by('order', 'id'), many=True).data


class JournalItems(_ItemsBase):
    def post(self, request, pk):
        j = _journal(request, pk)
        s = self._ser(j, data=request.data)
        s.is_valid(raise_exception=True)
        last = getattr(j, self.related).order_by('-order').first()
        s.save(journal=j, order=s.validated_data.get('order', (last.order + 1) if last else 0))
        return Response(self._rows(j), status=status.HTTP_201_CREATED)


class JournalItemsReorder(_ItemsBase):
    def post(self, request, pk):
        j = _journal(request, pk)
        ids = [int(i) for i in request.data.get('ids') or []]
        qs = getattr(j, self.related)
        if set(ids) != set(qs.values_list('pk', flat=True)):
            raise ValidationError('Send every item of this list, in the new order.')
        with transaction.atomic():
            for i, item_id in enumerate(ids):
                qs.filter(pk=item_id).update(order=i)
        return Response(self._rows(j))


class JournalItem(_ItemsBase):
    def _get(self, request, item_id):
        item = get_object_or_404(self.model, pk=item_id)
        return item, _journal(request, item.journal_id)

    def patch(self, request, item_id):
        item, j = self._get(request, item_id)
        s = self._ser(j, item, data=request.data, partial=True)
        s.is_valid(raise_exception=True)
        s.save()
        return Response(self._rows(j))

    def delete(self, request, item_id):
        item, j = self._get(request, item_id)
        item.delete()
        return Response(self._rows(j))


def _kinds(model, serializer, related):
    attrs = {'model': model, 'serializer_class': serializer, 'related': related}
    return tuple(type(f'{base.__name__}_{related}', (base,), attrs)
                 for base in (JournalItems, JournalItemsReorder, JournalItem))


PageList, PageReorder, PageDetail = _kinds(JournalPage, PageSerializer, 'pages')
GuidelineList, GuidelineReorder, GuidelineDetail = _kinds(Rubric, GuidelineSerializer, 'rubrics')
ChecklistList, ChecklistReorder, _ChecklistDetail = _kinds(ChecklistItem, ChecklistSerializer, 'checklist_items')


class ChecklistDetail(_ChecklistDetail):
    def delete(self, request, item_id):
        """Items authors have answered are kept for the record and hidden instead."""
        item, j = self._get(request, item_id)
        kept = False
        if item.responses.exists():
            kept = True
        else:
            try:
                item.delete()
            except ProtectedError:
                kept = True
        if kept:
            item.is_active = False
            item.save(update_fields=['is_active'])
        return Response({'kept': kept, 'items': self._rows(j)})


class JournalTeam(APIView):
    """Grant an editorial role on this journal: ``{"user_id", "role"}``."""
    permission_classes = (IsAuthenticated, IsJournalStaff)

    def post(self, request, pk):
        j = _journal(request, pk)
        role = request.data.get('role')
        if role not in dict(JournalRole.ROLE_CHOICES):
            raise ValidationError({'role': 'Choose a role.'})
        user = User.objects.filter(pk=request.data.get('user_id'), is_active=True).first()
        if not user:
            raise ValidationError({'user_id': 'Choose someone with an active account.'})
        _, created = JournalRole.objects.get_or_create(user=user, journal=j, role=role,
                                                       defaults={'granted_by': request.user})
        if not created:
            raise ValidationError({'user_id': 'They already have that role on this journal.'})
        return Response(_team(j), status=status.HTTP_201_CREATED)


class JournalTeamRole(APIView):
    permission_classes = (IsAuthenticated, IsJournalStaff)

    def delete(self, request, pk, role_id):
        j = _journal(request, pk)
        r = get_object_or_404(JournalRole, pk=role_id, journal=j)
        if r.role == JournalRole.ROLE_CHIEF_EDITOR and not JournalRole.objects.filter(
                journal=j, role=JournalRole.ROLE_CHIEF_EDITOR).exclude(pk=r.pk).exists():
            raise ValidationError('This is the journal’s only Editor-in-Chief. Add another before removing this one.')
        r.delete()
        return Response(_team(j))


# ------------------------------------------------------------------ hero slides

class HeroSlideSerializer(serializers.ModelSerializer):
    image = serializers.ImageField(required=False)

    class Meta:
        model = HeroSlide
        fields = ('id', 'title', 'subtitle', 'image', 'button_text', 'button_url', 'order', 'is_active')

    def validate_image(self, f):
        _check_image(f, 'image')
        return f

    def validate_button_url(self, v):
        v = (v or '').strip()
        if v and not (v.startswith('/') or v.startswith('https://') or v.startswith('http://')):
            raise ValidationError('Use a link starting with / or https://')
        return v

    def validate(self, attrs):
        if not self.instance and not attrs.get('image'):
            raise ValidationError({'image': 'Add an image.'})
        if not self.instance and 'is_active' not in self.initial_data:
            attrs['is_active'] = True   # form data reads a missing checkbox as "off"
        return attrs


def _slides(request):
    return HeroSlideSerializer(HeroSlide.objects.order_by('order', 'id'), many=True, context={'request': request}).data


class HeroSlides(APIView):
    permission_classes = (IsAuthenticated, IsSiteAdmin)

    def get(self, request):
        return Response(_slides(request))

    def post(self, request):
        s = HeroSlideSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        last = HeroSlide.objects.order_by('-order').first()
        s.save(order=(last.order + 1) if last else 0)
        return Response(_slides(request), status=status.HTTP_201_CREATED)


class HeroSlideDetail(APIView):
    permission_classes = (IsAuthenticated, IsSiteAdmin)

    def patch(self, request, pk):
        slide = get_object_or_404(HeroSlide, pk=pk)
        old = slide.image.name if 'image' in request.FILES else None
        s = HeroSlideSerializer(slide, data=request.data, partial=True)
        s.is_valid(raise_exception=True)
        s.save()
        if old:
            slide.image.storage.delete(old)
        return Response(_slides(request))

    def delete(self, request, pk):
        slide = get_object_or_404(HeroSlide, pk=pk)
        if slide.image:
            slide.image.delete(save=False)
        slide.delete()
        return Response(_slides(request))


class HeroSlidesReorder(APIView):
    permission_classes = (IsAuthenticated, IsSiteAdmin)

    def post(self, request):
        ids = [int(i) for i in request.data.get('ids') or []]
        if set(ids) != set(HeroSlide.objects.values_list('pk', flat=True)):
            raise ValidationError('Send every slide, in the new order.')
        with transaction.atomic():
            for i, sid in enumerate(ids):
                HeroSlide.objects.filter(pk=sid).update(order=i)
        return Response(_slides(request))


# ------------------------------------------------- indexing & memberships

class IndexingSerializer(serializers.ModelSerializer):
    logo = serializers.ImageField(required=False, allow_null=True)

    class Meta:
        model = IndexingService
        fields = ('id', 'journal', 'name', 'url', 'logo', 'is_active')

    def validate_url(self, v):
        if v and not v.lower().startswith(('http://', 'https://')):
            raise ValidationError('Use a full web address starting with https://.')
        return v

    def validate_logo(self, f):
        if f and f.size > 2 * 1024 * 1024:
            raise ValidationError('Images must be 2 MB or smaller.')
        return f

    def to_representation(self, obj):
        return {'id': obj.pk, 'journal': obj.journal_id, 'name': obj.name, 'url': obj.url,
                'logo': obj.logo.url if obj.logo else None, 'is_active': obj.is_active}


def _indexing():
    return IndexingSerializer(IndexingService.objects.all(), many=True).data


def _plain(request):
    """Form data as a dict, so a field that wasn't sent isn't read as empty."""
    d = {k: request.data.get(k) for k in request.data.keys()}
    if d.get('journal') == '':
        d['journal'] = None
    return d


class IndexingList(APIView):
    permission_classes = (IsAuthenticated, IsSiteAdmin)

    def get(self, request):
        return Response(_indexing())

    def post(self, request):
        s = IndexingSerializer(data=_plain(request))
        s.is_valid(raise_exception=True)
        last = IndexingService.objects.order_by('-order').first()
        s.save(order=(last.order + 1) if last else 0)
        return Response(_indexing(), status=status.HTTP_201_CREATED)


class IndexingDetail(APIView):
    permission_classes = (IsAuthenticated, IsSiteAdmin)

    def patch(self, request, pk):
        obj = get_object_or_404(IndexingService, pk=pk)
        s = IndexingSerializer(obj, data=_plain(request), partial=True)
        s.is_valid(raise_exception=True)
        s.save()
        return Response(_indexing())

    def delete(self, request, pk):
        get_object_or_404(IndexingService, pk=pk).delete()
        return Response(_indexing())
