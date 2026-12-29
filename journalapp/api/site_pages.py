"""Console editing of the site's own pages: About us, Privacy, and any others."""
from django.db.models import Max
from django.shortcuts import get_object_or_404
from django.utils.text import slugify
from rest_framework import serializers, status
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from ..models import SitePage
from .permissions import IsSiteAdmin
from .serializers import RichTextField


class SitePageSerializer(serializers.ModelSerializer):
    content = RichTextField(allow_blank=True, required=False)
    built_in = serializers.SerializerMethodField()

    class Meta:
        model = SitePage
        fields = ('id', 'slug', 'title', 'content', 'is_published', 'show_in_footer', 'path', 'built_in', 'updated_at')
        read_only_fields = ('slug', 'updated_at')

    def get_built_in(self, obj):
        return obj.slug in SitePage.BUILT_IN

    def validate(self, attrs):
        def now(f):
            return attrs.get(f, getattr(self.instance, f, None))
        if now('is_published') and not now('content'):
            raise ValidationError({'content': 'Write something before publishing the page.'})
        return attrs


def _all():
    return SitePageSerializer(SitePage.objects.all(), many=True).data


class SitePages(APIView):
    permission_classes = (IsAuthenticated, IsSiteAdmin)

    def get(self, request):
        return Response(_all())

    def post(self, request):
        s = SitePageSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        base = slugify(s.validated_data['title'])[:70]
        if not base:
            raise ValidationError({'title': 'Use some letters or numbers in the title.'})
        slug, n = base, 2
        while SitePage.objects.filter(slug=slug).exists():
            slug, n = f'{base}-{n}', n + 1
        s.save(slug=slug, order=(SitePage.objects.aggregate(m=Max('order'))['m'] or 0) + 1)
        return Response(s.data, status=status.HTTP_201_CREATED)


class SitePageDetail(APIView):
    permission_classes = (IsAuthenticated, IsSiteAdmin)

    def patch(self, request, pk):
        s = SitePageSerializer(get_object_or_404(SitePage, pk=pk), data=request.data, partial=True)
        s.is_valid(raise_exception=True)
        s.save()
        return Response(s.data)

    def delete(self, request, pk):
        page = get_object_or_404(SitePage, pk=pk)
        if page.slug in SitePage.BUILT_IN:
            raise ValidationError('This page is built in. Unpublish it instead.')
        page.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)
