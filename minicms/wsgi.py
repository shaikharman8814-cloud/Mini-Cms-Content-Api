"""WSGI entry point used by real web servers (e.g. gunicorn)."""
import os

from django.core.wsgi import get_wsgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "minicms.settings")
application = get_wsgi_application()
