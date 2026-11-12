"""WSGI entry point for production (gunicorn) and development (flask run)."""
from app import create_app

app = create_app()
