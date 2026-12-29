"""Sign in with Google (OpenID Connect, authorization-code flow).

``/auth/google/`` sends the visitor to Google; Google sends them back to
``/auth/google/callback/`` with a one-time code, which we swap for an ID token
over a direct HTTPS call. Keys live in .env (GOOGLE_CLIENT_ID / _SECRET); site
admins can switch the button off in Site settings.

Registering here doesn't prove you own an email address, so a Google sign-in
never silently takes over an account that has a password: the person enters that
password once, and the two are linked from then on.
"""
import base64
import json
import logging
import secrets
import time
from urllib.parse import urlencode

import requests
from django.conf import settings
from django.contrib.auth import get_user_model, login
from django.db import IntegrityError
from django.shortcuts import redirect
from django.urls import reverse
from django.utils.crypto import constant_time_compare
from django.views.decorators.http import require_GET

logger = logging.getLogger('journalapp')
User = get_user_model()

AUTH_URL = 'https://accounts.google.com/o/oauth2/v2/auth'
TOKEN_URL = 'https://oauth2.googleapis.com/token'
ISSUERS = ('https://accounts.google.com', 'accounts.google.com')
LINK_MINUTES = 15
BACKEND = 'django.contrib.auth.backends.ModelBackend'


def is_configured():
    return bool(settings.GOOGLE_CLIENT_ID and settings.GOOGLE_CLIENT_SECRET)


def is_enabled():
    from .models import SiteSettings
    return is_configured() and SiteSettings.load().google_sign_in


def redirect_uri(request):
    return request.build_absolute_uri(reverse('google_callback'))


def _fail(code):
    return redirect(f"{reverse('login')}?{urlencode({'google': code})}")


@require_GET
def start(request):
    from .api.account import safe_next
    if request.user.is_authenticated:
        return redirect(safe_next(request, request.GET.get('next'), request.user))
    if not is_enabled():
        return _fail('off')
    flow = {'state': secrets.token_urlsafe(32), 'nonce': secrets.token_urlsafe(32),
            'next': request.GET.get('next', '')[:500]}
    request.session['google_flow'] = flow
    return redirect(f'{AUTH_URL}?' + urlencode({
        'client_id': settings.GOOGLE_CLIENT_ID, 'redirect_uri': redirect_uri(request), 'response_type': 'code',
        'scope': 'openid email profile', 'state': flow['state'], 'nonce': flow['nonce'], 'prompt': 'select_account',
    }))


def fetch_claims(code, uri):
    """Swap the one-time code for the person's ID-token claims, or None."""
    try:
        r = requests.post(TOKEN_URL, timeout=15, data={
            'code': code, 'client_id': settings.GOOGLE_CLIENT_ID, 'client_secret': settings.GOOGLE_CLIENT_SECRET,
            'redirect_uri': uri, 'grant_type': 'authorization_code'})
        if not r.ok:
            logger.error('Google sign-in: token request refused (%s)', r.status_code)
            return None
        # Received straight from Google over TLS, so the signature needn't be checked (OIDC Core 3.1.3.7).
        payload = r.json()['id_token'].split('.')[1]
        return json.loads(base64.urlsafe_b64decode(payload + '=' * (-len(payload) % 4)))
    except (requests.RequestException, ValueError, KeyError, IndexError):
        logger.error('Google sign-in: token request failed', exc_info=True)
        return None


def _valid(claims, nonce):
    return (claims.get('iss') in ISSUERS and claims.get('aud') == settings.GOOGLE_CLIENT_ID
            and claims.get('exp', 0) > time.time() and claims.get('sub') and claims.get('email')
            and constant_time_compare(str(claims.get('nonce', '')), nonce))


@require_GET
def callback(request):
    from .api.account import safe_next
    flow = request.session.pop('google_flow', None)
    if not is_enabled():
        return _fail('off')
    if not flow or not constant_time_compare(request.GET.get('state', ''), flow['state']):
        return _fail('expired')
    if not request.GET.get('code'):
        return _fail('cancelled')
    claims = fetch_claims(request.GET['code'], redirect_uri(request))
    if not claims or not _valid(claims, flow['nonce']):
        return _fail('error')
    if claims.get('email_verified') not in (True, 'true'):
        return _fail('unverified')

    sub, email = str(claims['sub']), claims['email'].strip().lower()
    user = User.objects.filter(google_sub=sub).first()
    created = False
    if user is None:
        user = User.objects.filter(email__iexact=email).first()
        if user is None:
            try:
                user = User.objects.create_user(
                    email=email, password=None, google_sub=sub,
                    first_name=(claims.get('given_name') or '')[:30], last_name=(claims.get('family_name') or '')[:30])
                created = True
            except IntegrityError:          # two tabs at once
                return _fail('error')
        elif user.google_sub:               # this address is tied to a different Google account
            return _fail('other')
        elif user.is_active and (user.has_usable_password() or not _owns_address(claims, email)):
            request.session['google_link'] = {'sub': sub, 'email': email, 'at': time.time()}
            return redirect(f"{reverse('login')}?{urlencode({'google': 'link', 'next': flow['next']})}")
        elif user.is_active:                # invited, never set a password: Google proves the address is theirs
            user.google_sub = sub
            user.save(update_fields=['google_sub'])
    if not user.is_active:
        return _fail('inactive')
    login(request, user, backend=BACKEND)
    if created:
        try:
            from .views import send_welcome_email
            send_welcome_email(request, user)
        except Exception:
            logger.error('Welcome email failed', exc_info=True)
    return redirect(safe_next(request, flow['next'], user))


def _owns_address(claims, email):
    """Google vouches for current ownership only of Gmail and Workspace addresses."""
    return email.endswith('@gmail.com') or bool(claims.get('hd'))


def take_pending_link(request):
    """Read (and clear) a waiting link. Call before ``login()``, which may reset the session."""
    link = request.session.pop('google_link', None)
    return link if link and time.time() - link['at'] < LINK_MINUTES * 60 else None


def finish_link(link, user):
    """After a password sign-in: connect the Google account that sent them here."""
    if link and not user.google_sub and user.email.lower() == link['email'] \
            and not User.objects.filter(google_sub=link['sub']).exists():
        user.google_sub = link['sub']
        user.save(update_fields=['google_sub'])
        return True
    return False
