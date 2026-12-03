"""Django settings for the CartSense backend."""

import os
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent  # backend/
REPO_ROOT = BASE_DIR.parent

# ml/ is the perception library at the repo root. Django imports it; it never imports Django.
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

SECRET_KEY = os.environ.get("CARTSENSE_SECRET_KEY", "dev-only-insecure-key")
DEBUG = os.environ.get("CARTSENSE_DEBUG", "1") == "1"
ALLOWED_HOSTS = os.environ.get("CARTSENSE_ALLOWED_HOSTS", "localhost,127.0.0.1").split(
    ","
)
# The Vite dev server proxies /api, so its origin differs from Django's host.
CSRF_TRUSTED_ORIGINS = os.environ.get(
    "CARTSENSE_CSRF_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173"
).split(",")

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "api",
    "catalogue",
    "carts",
    "dashboard",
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

ROOT_URLCONF = "cartsense.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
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

WSGI_APPLICATION = "cartsense.wsgi.application"

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": BASE_DIR / "db.sqlite3",
    }
}

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": ("django.contrib.auth.password_validation." "MinimumLengthValidator")},
]

LANGUAGE_CODE = "en-in"
TIME_ZONE = "Asia/Kolkata"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"

# The built frontend is served as a single-page app; see api.views.spa_index.
FRONTEND_DIST = REPO_ROOT / "frontend" / "dist"

# Retained exception crops. Bounded and pruned; see carts.crops.
CROPS_ROOT = BASE_DIR / "crops"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# A frame is at most 3 MB (carts.views.MAX_FRAME_BYTES); give the upload parser
# headroom and let the view reject anything above its own limit.
DATA_UPLOAD_MAX_MEMORY_SIZE = 4 * 1024 * 1024

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework.authentication.SessionAuthentication",
        "carts.auth.DeviceTokenAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.IsAuthenticated",
    ],
}
