import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


def env(name, default=None):
    return os.environ.get(name, default)


SECRET_KEY = env("DJANGO_SECRET_KEY", "dev-only-insecure-key-change-me")
DEBUG = env("DJANGO_DEBUG", "1") == "1"
ALLOWED_HOSTS = env("DJANGO_ALLOWED_HOSTS", "*").split(",")

INSTALLED_APPS = [
    "django.contrib.contenttypes",
    "django.contrib.staticfiles",
    "django.contrib.gis",
    "stations",
    "trips",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.middleware.common.CommonMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"

TEMPLATES = [{
    "BACKEND": "django.template.backends.django.DjangoTemplates",
    "DIRS": [],
    "APP_DIRS": True,
    "OPTIONS": {"context_processors": ["django.template.context_processors.request"]},
}]

DATABASES = {
    "default": {
        "ENGINE": "django.contrib.gis.db.backends.postgis",
        "NAME": env("POSTGRES_DB", "fuelroute"),
        "USER": env("POSTGRES_USER", "postgres"),
        "PASSWORD": env("POSTGRES_PASSWORD", "postgres"),
        "HOST": env("POSTGRES_HOST", "localhost"),
        "PORT": env("POSTGRES_PORT", "5432"),
        "CONN_MAX_AGE": 60,
    }
}

# Cache: in-process by default
if env("REDIS_URL"):
    CACHES = {"default": {"BACKEND": "django.core.cache.backends.redis.RedisCache", "LOCATION": env("REDIS_URL")}}
else:
    CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
USE_TZ = True
STATIC_URL = "static/"

# ---- Vehicle / planner ----
VEHICLE_RANGE_MILES = float(env("VEHICLE_RANGE_MILES", "500"))
VEHICLE_MPG = float(env("VEHICLE_MPG", "10"))
CORRIDOR_MILES = float(env("CORRIDOR_MILES", "10"))   
RESULT_CACHE_SECONDS = int(env("RESULT_CACHE_SECONDS", str(24 * 3600)))

# ---- External services ----
ORS_API_KEY = env("ORS_API_KEY", "")
ROUTING_PROVIDER = env("ROUTING_PROVIDER", "ors" if ORS_API_KEY else "osrm")
ORS_BASE_URL = env("ORS_BASE_URL", "https://api.openrouteservice.org")
OSRM_BASE_URL = env("OSRM_BASE_URL", "https://router.project-osrm.org")
NOMINATIM_URL = env("NOMINATIM_URL", "https://nominatim.openstreetmap.org/search")
HTTP_USER_AGENT = env("HTTP_USER_AGENT", "fuelroute-assessment/1.0 (set HTTP_USER_AGENT to your contact email)")
HTTP_TIMEOUT_SECONDS = float(env("HTTP_TIMEOUT_SECONDS", "25"))

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "loggers": {"trips": {"handlers": ["console"], "level": env("LOG_LEVEL", "INFO")}},
}
