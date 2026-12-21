import os
from supabase import create_client, Client

# Public values: the same ones the frontend ships in frontend/app.js. The backend only
# verifies access tokens, which the publishable key is enough for. Never put the secret
# (sb_secret_... / service_role) key here or in SUPABASE_PUBLISHABLE_KEY.
DEFAULT_SUPABASE_URL = 'https://tbokghiaojsiowuvhius.supabase.co'
DEFAULT_SUPABASE_PUBLISHABLE_KEY = 'sb_publishable_G67f7Q8eIbR8WlzDIf7Dag_pPk5nx9o'

_client: Client | None = None


def get_supabase() -> Client:
    global _client
    if _client is None:
        url = os.environ.get('SUPABASE_URL', DEFAULT_SUPABASE_URL)
        key = os.environ.get('SUPABASE_PUBLISHABLE_KEY', DEFAULT_SUPABASE_PUBLISHABLE_KEY)
        _client = create_client(url, key)
    return _client
