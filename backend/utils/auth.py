from flask import request, g, jsonify

from backend.utils.supabase import get_supabase

# Endpoints reachable without a token. Everything else requires a valid Supabase session.
PUBLIC_ENDPOINTS = {'health.health'}


def _check_token():
    header = request.headers.get('Authorization', '')
    if not header.startswith('Bearer '):
        return jsonify({'error': 'missing bearer token'}), 401
    token = header.removeprefix('Bearer ')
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
