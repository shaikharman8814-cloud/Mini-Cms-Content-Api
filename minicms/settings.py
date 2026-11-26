"""Project settings. Only what a Mini CMS needs, nothing more.

Every value that a real server must change reads an environment variable,
and falls back to the development value. That is the whole "deployment" story.
"""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

# Development-only key. On a real server set DJANGO_SECRET_KEY instead.
SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "dev-only-not-secret")
# Local demos run with DEBUG on. Production sets DJANGO_DEBUG=0.
DEBUG = os.environ.get("DJANGO_DEBUG", "1") == "1"
# "*" is easy for local demos. Production sets DJANGO_ALLOWED_HOSTS=example.com
ALLOWED_HOSTS = [
    host.strip()
    for host in os.environ.get("DJANGO_ALLOWED_HOSTS", "*").split(",")
    if host.strip()
]

# Password for the write endpoints (POST/PUT/PATCH/DELETE), sent in the
# X-API-Key header. Change it on a real server with MINICMS_WRITE_KEY.
API_WRITE_KEY = os.environ.get("MINICMS_WRITE_KEY", "dev-write-key")

INSTALLED_APPS = [
    "django.contrib.admin",  # the editing screens for pages
    "django.contrib.auth",  # login for the admin
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "pages",
]

MIDDLEWARE = [
    # WhiteNoise: serves the CSS/JS/admin styles from inside the app, so a host
    # without a separate web server (Vercel) can still show a styled admin.
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
]

ROOT_URLCONF = "minicms.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ]
        },
    }
]

# Locally the database is one SQLite file, db.sqlite3, created by `migrate`.
# A hosting service like Vercel has no writable disk, so there the database is
# a hosted PostgreSQL and its whole address arrives in one variable,
# DATABASE_URL. Nothing else in the project changes.
DATABASE_URL = os.environ.get("DATABASE_URL")
if DATABASE_URL:
    import dj_database_url

    DATABASES = {"default": dj_database_url.parse(DATABASE_URL, conn_max_age=600)}
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": BASE_DIR / "db.sqlite3",
        }
    }

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
USE_TZ = True
STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"  # filled by `collectstatic` on a server
# WhiteNoise finds the static files directly in the installed apps, so no
# `collectstatic` step is needed on the host.
STATICFILES_STORAGE = "whitenoise.storage.CompressedStaticFilesStorage"
WHITENOISE_USE_FINDERS = True

# Vercel ends HTTPS at its proxy and forwards plain HTTP. This line tells Django
# that the original request was HTTPS, which keeps the admin login (CSRF check)
# and secure cookies working.
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

# Optional: extra trusted origins, comma separated, e.g.
# DJANGO_CSRF_TRUSTED_ORIGINS=https://mini-cms.vercel.app
CSRF_TRUSTED_ORIGINS = [
    origin.strip()
    for origin in os.environ.get("DJANGO_CSRF_TRUSTED_ORIGINS", "").split(",")
    if origin.strip()
]

# Uploaded page images live here. `runserver` serves them in DEBUG mode only.
MEDIA_URL = "media/"
MEDIA_ROOT = BASE_DIR / "media"
