import os
from pathlib import Path


SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "local-sirius-development-only")
DEBUG = False


def env_list(name, default):
    return [item.strip() for item in os.environ.get(name, default).split(",") if item.strip()]


# Docker probes the API over IPv4 loopback even when public hostnames change.
ALLOWED_HOSTS = ["127.0.0.1", *env_list("DJANGO_ALLOWED_HOSTS", "localhost")]
CORS_ALLOWED_ORIGINS = env_list("CORS_ALLOWED_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000")
CORS_URLS_REGEX = r"^/api/"
CSRF_TRUSTED_ORIGINS = env_list("DJANGO_CSRF_TRUSTED_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000")
CSRF_FAILURE_VIEW = "config.account.csrf_failure"
SESSION_COOKIE_NAME = "sirius_sessionid"
CSRF_COOKIE_NAME = "sirius_csrftoken"
SESSION_COOKIE_SECURE = os.environ.get("DJANGO_SECURE_COOKIES", "false").lower() == "true"
CSRF_COOKIE_SECURE = SESSION_COOKIE_SECURE

ROOT_URLCONF = "config.urls"
INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.messages",
    "django.contrib.sessions",
    "django.contrib.staticfiles",
    "rest_framework",
    "corsheaders",
    "events",
]
MIDDLEWARE = [
    "corsheaders.middleware.CorsMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "config.middleware.moscow_time_for_admin",
]
TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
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
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": os.environ.get("POSTGRES_DB", "sirius"),
        "USER": os.environ.get("POSTGRES_USER", "sirius"),
        "PASSWORD": os.environ.get("POSTGRES_PASSWORD", "sirius-local"),
        "HOST": os.environ.get("POSTGRES_HOST", "db"),
        "PORT": os.environ.get("POSTGRES_PORT", "5432"),
        "OPTIONS": {"connect_timeout": 3},
    }
}
REST_FRAMEWORK = {
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    # Параметр ?format= — фильтр афиши по формату события, а не выбор рендерера.
    "URL_FORMAT_OVERRIDE": None,
}
USE_TZ = True
LANGUAGE_CODE = "ru"
# Public site address for the admin's "view on site" links.
SITE_URL = os.environ.get("DJANGO_SITE_URL", "http://localhost:3000").rstrip("/")

DATA_DIR = Path(__file__).resolve().parents[2] / "data" / "backend"
STATIC_URL = "/static/"
STATIC_ROOT = DATA_DIR / "static_files"
MEDIA_URL = "/media/"
MEDIA_ROOT = DATA_DIR / "media_files"
