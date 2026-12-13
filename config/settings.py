"""Configuración de SmartConnect.

Los valores que cambian entre la máquina local y el servidor se leen de variables de
entorno. Si existe un archivo .env junto a manage.py, se carga primero (las variables
ya definidas en el sistema tienen prioridad). Ver .env.example y despliegue/GUIA_AWS.md.
"""
import os
from datetime import timedelta
from pathlib import Path
import dj_database_url
from django.core.exceptions import ImproperlyConfigured
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / '.env')

VERDADEROS = {'1', 'true', 'yes', 'si', 'sí', 'on'}


def env_bool(nombre, defecto=False):
    valor = os.environ.get(nombre)
    if valor is None or not valor.strip():
        return defecto
    return valor.strip().lower() in VERDADEROS


def env_lista(nombre, defecto=''):
    """Lista separada por comas, sin espacios ni elementos vacíos. Vacía: usa el defecto."""
    valor = os.environ.get(nombre, '').strip() or defecto
    return [item.strip() for item in valor.split(',') if item.strip()]


def env_int(nombre, defecto=0):
    valor = os.environ.get(nombre, '').strip()
    return int(valor) if valor else defecto


# Por defecto False: en local se activa con DEBUG=True en el .env.
DEBUG = env_bool('DEBUG', False)

# También firma los JWT. Obligatoria con DEBUG=False; en local hay una clave de desarrollo.
SECRET_KEY = os.environ.get('SECRET_KEY', '').strip()
SECRET_KEY_DESDE_ENTORNO = bool(SECRET_KEY)
if not SECRET_KEY:
    if not DEBUG:
        raise ImproperlyConfigured(
            'Falta SECRET_KEY. Con DEBUG=False es obligatoria: defínela en el .env del servidor '
            '(en local, copia .env.example a .env, que trae DEBUG=True).'
        )
    SECRET_KEY = 'django-insecure-smartconnect-solo-desarrollo-local'

ALLOWED_HOSTS = env_lista('ALLOWED_HOSTS', '127.0.0.1,localhost')
# Orígenes completos con esquema, por ejemplo https://3-90-1-2.sslip.io (necesario para /admin/).
CSRF_TRUSTED_ORIGINS = env_lista('CSRF_TRUSTED_ORIGINS')

INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'rest_framework',
    'rest_framework_simplejwt',
    'personas',
    'terrenos',
    'viviendas',
    'accesos',
]
MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    # Sirve los estáticos del admin desde STATIC_ROOT sin configurar nginx para ellos.
    'whitenoise.middleware.WhiteNoiseMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]
ROOT_URLCONF = 'config.urls'
TEMPLATES = [{
    'BACKEND': 'django.template.backends.django.DjangoTemplates',
    'DIRS': [],
    'APP_DIRS': True,
    'OPTIONS': {'context_processors': [
        'django.template.context_processors.request',
        'django.contrib.auth.context_processors.auth',
        'django.contrib.messages.context_processors.messages',
    ]},
}]
WSGI_APPLICATION = 'config.wsgi.application'

# SQLite por defecto. Con DATABASE_URL (por ejemplo postgres://usuario:clave@host:5432/bd) se usa esa base.
DATABASE_URL = os.environ.get('DATABASE_URL', '').strip()
if DATABASE_URL:
    DATABASES = {'default': dj_database_url.parse(DATABASE_URL, conn_max_age=600, conn_health_checks=True)}
else:
    DATABASES = {'default': {
        'ENGINE': 'django.db.backends.sqlite3',
        'NAME': BASE_DIR / 'db.sqlite3',
        # Las pruebas usan un archivo y no la BD en memoria: con varios hilos, SQLite en memoria
        # compartida responde "table is locked" sin esperar, mientras que un archivo espera el
        # bloqueo igual que el servidor real (prueba de canje concurrente). Se borra al terminar.
        'TEST': {'NAME': BASE_DIR / 'db_pruebas.sqlite3'},
    }}

LANGUAGE_CODE = 'es-cl'
TIME_ZONE = 'America/Santiago'
USE_I18N = True
USE_TZ = True

STATIC_URL = 'static/'
# Destino de collectstatic; whitenoise sirve desde aquí.
STATIC_ROOT = BASE_DIR / 'staticfiles'
STORAGES = {
    'default': {'BACKEND': 'django.core.files.storage.FileSystemStorage'},
    # En producción: nombres con hash y archivos comprimidos (requiere collectstatic).
    'staticfiles': {'BACKEND': (
        'django.contrib.staticfiles.storage.StaticFilesStorage' if DEBUG
        else 'whitenoise.storage.CompressedManifestStaticFilesStorage'
    )},
}
DEFAULT_AUTO_FIELD = 'django.db.models.AutoField'

# Toda la API exige un token JWT válido, salvo las rutas de obtención y renovación.
REST_FRAMEWORK = {
    'DEFAULT_AUTHENTICATION_CLASSES': [
        'rest_framework_simplejwt.authentication.JWTAuthentication',
    ],
    'DEFAULT_PERMISSION_CLASSES': [
        'rest_framework.permissions.IsAuthenticated',
    ],
    # Todos los listados se paginan (10 por página, ?page_size= hasta 100) y aceptan
    # ?ordering=. El alcance y los filtros ya vienen aplicados en get_queryset.
    'DEFAULT_PAGINATION_CLASS': 'config.paginacion.PaginacionEstandar',
    'DEFAULT_FILTER_BACKENDS': ['config.ordenamiento.OrdenamientoFilter'],
    # Tasas de ScopedRateThrottle: 'canje_qr' limita por IP el canje público de QR
    # (POST /api/accesos/invitacion/); al superarla responde 429.
    'DEFAULT_THROTTLE_RATES': {
        'canje_qr': os.environ.get('CANJE_QR_THROTTLE', '').strip() or '10/min',
    },
}
# El access autentica cada petición; el refresh solo sirve para pedir un access nuevo.
SIMPLE_JWT = {
    'ACCESS_TOKEN_LIFETIME': timedelta(minutes=30),
    'REFRESH_TOKEN_LIFETIME': timedelta(days=1),
    'AUTH_HEADER_TYPES': ('Bearer',),
}

# Clave de las cuentas que crean cargar_demo y seed_demo. En local, si no se define, es
# Demo1234!; con DEBUG=False no hay valor por defecto y esos comandos se niegan a correr.
SEED_CLAVE_DEMO = os.environ.get('SEED_CLAVE_DEMO', '').strip() or ('Demo1234!' if DEBUG else '')
# Base de las claves de los lectores de la demo (cargar_demo): cada lector usa esta clave más
# un sufijo (-principal, -peatonal). Vacía: la clave se genera al crear el lector y se muestra una vez.
DISPOSITIVO_CLAVE_DEMO = os.environ.get('DISPOSITIVO_CLAVE_DEMO', '').strip()

# Seguridad en producción. nginx termina el HTTPS y avisa con X-Forwarded-Proto.
if not DEBUG:
    SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    # False solo mientras el servidor aún no tiene certificado (ver GUIA_AWS.md).
    SECURE_SSL_REDIRECT = env_bool('SECURE_SSL_REDIRECT', True)
    # HSTS: 0 lo desactiva. Subirlo solo cuando el HTTPS ya funciona.
    SECURE_HSTS_SECONDS = env_int('SECURE_HSTS_SECONDS', 0)
    SECURE_HSTS_INCLUDE_SUBDOMAINS = env_bool('SECURE_HSTS_INCLUDE_SUBDOMAINS', True)
    SECURE_HSTS_PRELOAD = env_bool('SECURE_HSTS_PRELOAD', False)
    # Detrás de nginx (un proxy): el throttle toma la IP que nginx agrega al final de
    # X-Forwarded-For, no la que podría inventar el cliente al principio de ese header.
    REST_FRAMEWORK['NUM_PROXIES'] = 1

# Errores de las peticiones a la consola: gunicorn los deja en journalctl.
LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'handlers': {'consola': {'class': 'logging.StreamHandler'}},
    'loggers': {'django': {
        'handlers': ['consola'],
        'level': os.environ.get('DJANGO_LOG_LEVEL', '').strip().upper() or 'ERROR',
    }},
}
