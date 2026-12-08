"""
Django settings for the Textbook Marketplace.

What differs from a fresh `startproject`, and why:

  1. Secrets come from the environment: DATABASE_URL and SECRET_KEY live in .env on a laptop
     and in Vercel's Environment Variables in production, never in the repository.
  2. DEBUG is on locally and off on Vercel (Vercel sets the VERCEL variable).
  3. The database is our Neon PostgreSQL database, found through DATABASE_URL.
  4. Database first: the six tables are created by database/schema.sql, not by Django.
     The models in marketplace/models.py describe those tables (managed = False), and the
     app connects with a role that may only SELECT, INSERT, UPDATE and DELETE rows. That role
     cannot create tables, so this project never runs `migrate` (see MIGRATION_MODULES).
  5. Our `users` table is the login table (AUTH_USER_MODEL), and login sessions are kept in a
     signed cookie, so Django needs no session table in the database.
"""

import os
from pathlib import Path

import dj_database_url
from django.core.exceptions import ImproperlyConfigured
from django.core.management.utils import get_random_secret_key
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent

# Read .env (git-ignored) into the environment, if it exists. Vercel has no .env file.
load_dotenv(BASE_DIR / ".env")

# DEBUG is on on a laptop and off on Vercel.
DEBUG = "VERCEL" not in os.environ

SECRET_KEY = os.environ.get("SECRET_KEY")
if not SECRET_KEY:
    if not DEBUG:
        raise ImproperlyConfigured("Set SECRET_KEY in the Vercel project environment.")
    SECRET_KEY = get_random_secret_key()

ALLOWED_HOSTS = ["localhost", "127.0.0.1", "[::1]"]
if not DEBUG:
    # Vercel supplies hostnames without a scheme. Custom aliases can be listed separately.
    ALLOWED_HOSTS = [os.environ[key] for key in (
        "VERCEL_URL", "VERCEL_BRANCH_URL", "VERCEL_PROJECT_PRODUCTION_URL"
    ) if os.environ.get(key)]
    ALLOWED_HOSTS.extend(
        host.strip() for host in os.environ.get("DJANGO_ALLOWED_HOSTS", "").split(",") if host.strip()
    )
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SECURE_SSL_REDIRECT = True
    SECURE_HSTS_SECONDS = 31536000

INSTALLED_APPS = [
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "marketplace",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "django_project.urls"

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
            ],
        },
    },
]

WSGI_APPLICATION = "django_project.wsgi.application"  # Vercel reads this line to find the app

# A deployed function must use the shared PostgreSQL database.
database_url = os.environ.get("DATABASE_URL")
if not DEBUG and not database_url:
    raise ImproperlyConfigured("Set DATABASE_URL to the team's pooled Neon connection string.")
DATABASES = {
    "default": dj_database_url.parse(database_url or f"sqlite:///{BASE_DIR / 'db.sqlite3'}",
                                     conn_max_age=0)
}
if not DEBUG:
    database = DATABASES["default"]
    if database["ENGINE"] != "django.db.backends.postgresql":
        raise ImproperlyConfigured("DATABASE_URL must use PostgreSQL on Vercel.")
    sslmode = database.setdefault("OPTIONS", {}).setdefault("sslmode", "require")
    if sslmode not in {"require", "verify-ca", "verify-full"}:
        raise ImproperlyConfigured("The deployed PostgreSQL connection requires TLS.")
    database["DISABLE_SERVER_SIDE_CURSORS"] = True  # Neon uses transaction pooling.

# Database first (point 4 above): no Django migrations for any app. The tables our code
# uses are in database/schema.sql; Django's own tables (sessions, permissions) are not needed.
MIGRATION_MODULES = {app: None for app in ["auth", "contenttypes", "sessions", "marketplace"]}

# Log in with a row of our `users` table (email + password), see marketplace/models.py.
AUTH_USER_MODEL = "marketplace.User"
LOGIN_URL = "login"
LOGIN_REDIRECT_URL = "listing_list"
LOGOUT_REDIRECT_URL = "listing_list"

SESSION_ENGINE = "django.contrib.sessions.backends.signed_cookies"
SESSION_COOKIE_SECURE = not DEBUG  # cookies only over HTTPS in production
CSRF_COOKIE_SECURE = not DEBUG

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "en-us"

# The schema stores times as TIMESTAMP (without time zone), so the app works in local time:
# Django and PostgreSQL both use New York time, and what is stored is what is shown.
TIME_ZONE = "America/New_York"
USE_TZ = False
USE_I18N = True

STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"

DEFAULT_AUTO_FIELD = "django.db.models.AutoField"
