from functools import wraps
from flask import request, g, jsonify

from backend.utils.supabase import get_supabase


def require_auth(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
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
        return fn(*args, **kwargs)
    return wrapper
