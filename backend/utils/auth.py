import hmac
import os

from flask import request, g, jsonify

from backend.utils.supabase import get_supabase

# Endpoints reachable without a token. Everything else requires a valid Supabase session.
PUBLIC_ENDPOINTS = {'health.health'}


# Lets deploy/deploy.sh check and restart the scraper. Set INTERNAL_API_TOKEN in the VM's .env to a long
# random value (see DEPLOY.md). Shorter values are ignored so a weak token can never be accepted.
MIN_INTERNAL_TOKEN_LENGTH = 32


def _is_internal_token(token):
    expected = os.environ.get('INTERNAL_API_TOKEN', '')
    if len(expected) < MIN_INTERNAL_TOKEN_LENGTH:
        return False
    return hmac.compare_digest(token.encode(), expected.encode())


def _check_token():
    header = request.headers.get('Authorization', '')
    if not header.startswith('Bearer '):
        return jsonify({'error': 'missing bearer token'}), 401
    token = header.removeprefix('Bearer ')
    if _is_internal_token(token):
        g.user = None
        return None
    try:
        user = get_supabase().auth.get_user(token).user
    except Exception:
        return jsonify({'error': 'invalid token'}), 401
    if user is None:
        return jsonify({'error': 'invalid token'}), 401
    g.user = user
    return None


def init_auth(app):
    """Require a valid Supabase token on every route except PUBLIC_ENDPOINTS.

    CORS preflight (OPTIONS) requests are let through: browsers send them without
    the Authorization header, and flask-cors answers them.
    """
    @app.before_request
    def require_auth_globally():
        if request.method == 'OPTIONS' or request.endpoint in PUBLIC_ENDPOINTS:
            return None
        return _check_token()
