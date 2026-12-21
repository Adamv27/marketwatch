"""Production entrypoint: gunicorn wsgi:app

Importing main runs the same startup as local dev (dotenv, logging, mongo setup)
without starting Flask's debug server.
"""
import main  # noqa: F401
from backend import create_app

app = create_app()
