"""Serve the React single-page app (built from ``frontend/``).

Every URL the React router owns is routed here; Django returns the same HTML
shell and React Router picks the screen from the path. In development set
``VITE_DEV_SERVER`` to load the app from Vite with hot reload instead of the
committed build in ``static/app/``.
"""
from django.conf import settings
from django.shortcuts import render
from django.views.decorators.csrf import ensure_csrf_cookie


@ensure_csrf_cookie
def spa(request, *args, **kwargs):
    return render(request, 'spa/index.html', {
        'vite_dev_server': settings.VITE_DEV_SERVER.rstrip('/'),
    })
