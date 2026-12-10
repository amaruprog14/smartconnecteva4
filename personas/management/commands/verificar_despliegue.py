"""Resumen de la configuración activa, para revisar el servidor sin mostrar secretos.

Imprime DEBUG, los hosts, la base de datos y el origen de SECRET_KEY, además de los
ajustes de HTTPS y los estáticos. Nunca imprime SECRET_KEY, contraseñas ni claves:
solo si están definidas. Al final lista avisos de lo que conviene corregir.
"""
from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import DEFAULT_DB_ALIAS, connections
from django.db.migrations.executor import MigrationExecutor

# Clave publicada en el README para las cuentas de demo en local.
CLAVE_DEMO_LOCAL = 'Demo1234!'


def describir_base(db):
    """Motor y ubicación de la base, sin usuario ni contraseña."""
    motor = db['ENGINE'].rsplit('.', 1)[-1]
    if motor == 'sqlite3':
        return f'SQLite ({db["NAME"]})'
    nombres = {'postgresql': 'PostgreSQL', 'mysql': 'MySQL'}
    host = db.get('HOST') or 'localhost'
    puerto = f':{db["PORT"]}' if db.get('PORT') else ''
    return f'{nombres.get(motor, motor)} (base {db.get("NAME")} en {host}{puerto})'


def lista(valores):
    return ', '.join(valores) if valores else '(vacía)'


def si_no(valor):
    return 'sí' if valor else 'no'


class Command(BaseCommand):
    help = 'Muestra la configuración de despliegue (DEBUG, hosts, base de datos, SECRET_KEY) sin revelar secretos.'

    def handle(self, *args, **options):
        avisos = []
        escribir = self.stdout.write
        escribir(self.style.MIGRATE_HEADING('Verificación de despliegue de SmartConnect'))

        escribir(f'DEBUG: {settings.DEBUG}')
        if settings.DEBUG:
            avisos.append('DEBUG=True: correcto en local, nunca en el servidor.')

        escribir(f'ALLOWED_HOSTS: {lista(settings.ALLOWED_HOSTS)}')
        escribir(f'CSRF_TRUSTED_ORIGINS: {lista(settings.CSRF_TRUSTED_ORIGINS)}')
        if not settings.DEBUG and not settings.ALLOWED_HOSTS:
            avisos.append('ALLOWED_HOSTS está vacía: Django responderá 400 a todas las peticiones.')
        sin_esquema = [o for o in settings.CSRF_TRUSTED_ORIGINS if '://' not in o]
        if sin_esquema:
            avisos.append(f'CSRF_TRUSTED_ORIGINS sin esquema (falta https://): {lista(sin_esquema)}.')

        db = settings.DATABASES[DEFAULT_DB_ALIAS]
        escribir(f'Base de datos: {describir_base(db)}')
        escribir(f'  Origen: {"DATABASE_URL" if settings.DATABASE_URL else "SQLite por defecto (sin DATABASE_URL)"}')
        try:
            conexion = connections[DEFAULT_DB_ALIAS]
            executor = MigrationExecutor(conexion)
            pendientes = executor.migration_plan(executor.loader.graph.leaf_nodes())
            escribir(f'  Conexión: correcta. Migraciones pendientes: {len(pendientes)}')
            if pendientes:
                avisos.append('Hay migraciones pendientes: ejecuta manage.py migrate.')
        except Exception as error:  # Se informa el tipo de error, no la cadena de conexión.
            escribir(f'  Conexión: falló ({type(error).__name__})')
            avisos.append('No se pudo conectar a la base de datos.')

        if settings.SECRET_KEY_DESDE_ENTORNO:
            escribir('SECRET_KEY: viene del entorno (.env o variable del sistema)')
            if len(settings.SECRET_KEY) < 50:
                avisos.append('SECRET_KEY tiene menos de 50 caracteres: genera una más larga.')
        else:
            escribir('SECRET_KEY: clave de desarrollo del código (solo se admite con DEBUG=True)')

        escribir('HTTPS:')
        escribir(f'  SECURE_PROXY_SSL_HEADER: {si_no(getattr(settings, "SECURE_PROXY_SSL_HEADER", None))}')
        escribir(f'  SECURE_SSL_REDIRECT: {settings.SECURE_SSL_REDIRECT}')
        escribir(f'  Cookies seguras (sesión / CSRF): {settings.SESSION_COOKIE_SECURE} / {settings.CSRF_COOKIE_SECURE}')
        escribir(f'  SECURE_HSTS_SECONDS: {settings.SECURE_HSTS_SECONDS}')
        if not settings.DEBUG and not settings.SECURE_SSL_REDIRECT:
            avisos.append('SECURE_SSL_REDIRECT=False: actívalo cuando certbot haya instalado el certificado.')

        static_root = settings.STATIC_ROOT
        hay_estaticos = bool(static_root) and (static_root / 'admin').is_dir()
        escribir(f'STATIC_ROOT: {static_root} ({"con archivos" if hay_estaticos else "sin collectstatic"})')
        if not settings.DEBUG and not hay_estaticos:
            avisos.append('Faltan los estáticos: ejecuta manage.py collectstatic --noinput.')

        escribir('Datos de demostración y reservas:')
        if not settings.SEED_CLAVE_DEMO:
            estado_seed = 'no definida (cargar_demo y seed_demo no se ejecutarán)'
        elif settings.SEED_CLAVE_DEMO == CLAVE_DEMO_LOCAL:
            estado_seed = 'la clave pública del README'
            if not settings.DEBUG:
                avisos.append('SEED_CLAVE_DEMO es la clave del README: cámbiala en el servidor.')
        else:
            estado_seed = 'definida'
        escribir(f'  SEED_CLAVE_DEMO: {estado_seed}')
        escribir(f'  DISPOSITIVO_CLAVE_DEMO: {"definida" if settings.DISPOSITIVO_CLAVE_DEMO else "no definida"}')
        escribir(f'  Throttle canje QR: {settings.REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"]["canje_qr"]}')

        escribir('')
        if avisos:
            escribir(self.style.WARNING(f'Avisos ({len(avisos)}):'))
            for aviso in avisos:
                escribir(self.style.WARNING(f'  - {aviso}'))
        else:
            escribir(self.style.SUCCESS('Sin avisos.'))
