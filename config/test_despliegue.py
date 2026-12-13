"""Pruebas de la configuración de producción (DEBUG=False detrás de nginx con HTTPS)."""
import json
import os
import subprocess
import sys
from io import StringIO
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management import CommandError, call_command
from django.test import SimpleTestCase, TestCase, override_settings

DOMINIO = '3-90-1-2.sslip.io'
# Lo que deja settings.py con DEBUG=False; override_settings no vuelve a ejecutar settings.py.
PRODUCCION = {
    'DEBUG': False,
    'ALLOWED_HOSTS': [DOMINIO],
    'CSRF_TRUSTED_ORIGINS': [f'https://{DOMINIO}'],
    'SECURE_PROXY_SSL_HEADER': ('HTTP_X_FORWARDED_PROTO', 'https'),
    'SECURE_SSL_REDIRECT': True,
    'SESSION_COOKIE_SECURE': True,
    'CSRF_COOKIE_SECURE': True,
}
# Cabeceras que envía nginx en una petición HTTPS al dominio.
VIA_HTTPS = {'HTTP_HOST': DOMINIO, 'HTTP_X_FORWARDED_PROTO': 'https'}
VARIABLES = (
    'DEBUG', 'SECRET_KEY', 'ALLOWED_HOSTS', 'CSRF_TRUSTED_ORIGINS', 'DATABASE_URL', 'SECURE_SSL_REDIRECT',
    'SECURE_HSTS_SECONDS', 'SECURE_HSTS_INCLUDE_SUBDOMAINS', 'SECURE_HSTS_PRELOAD', 'SEED_CLAVE_DEMO',
    'DISPOSITIVO_CLAVE_DEMO', 'CANJE_QR_THROTTLE', 'DJANGO_LOG_LEVEL',
)
# Ejecuta settings.py como módulo (sin django.setup(), que exigiría psycopg para PostgreSQL)
# y aplica LOGGING como lo haría Django.
LEER_SETTINGS = """
import json, logging.config
import config.settings as settings
logging.config.dictConfig(settings.LOGGING)
# Valores por defecto de Django para los ajustes que settings.py solo define con DEBUG=False.
g = lambda nombre, defecto: getattr(settings, nombre, defecto)
db = settings.DATABASES['default']
print(json.dumps({
    'DEBUG': settings.DEBUG, 'ALLOWED_HOSTS': settings.ALLOWED_HOSTS,
    'CSRF_TRUSTED_ORIGINS': settings.CSRF_TRUSTED_ORIGINS,
    'SECRET_KEY_DESDE_ENTORNO': settings.SECRET_KEY_DESDE_ENTORNO,
    'ENGINE': db['ENGINE'], 'DB_NAME': str(db['NAME']), 'DB_HOST': db.get('HOST', ''),
    'SECURE_PROXY_SSL_HEADER': g('SECURE_PROXY_SSL_HEADER', None),
    'SECURE_SSL_REDIRECT': g('SECURE_SSL_REDIRECT', False),
    'SESSION_COOKIE_SECURE': g('SESSION_COOKIE_SECURE', False), 'CSRF_COOKIE_SECURE': g('CSRF_COOKIE_SECURE', False),
    'SECURE_HSTS_SECONDS': g('SECURE_HSTS_SECONDS', 0),
    'STATICFILES': settings.STORAGES['staticfiles']['BACKEND'],
    'SEED_CLAVE_DEMO': settings.SEED_CLAVE_DEMO,
    'CANJE_QR': settings.REST_FRAMEWORK['DEFAULT_THROTTLE_RATES']['canje_qr'],
    'NUM_PROXIES': settings.REST_FRAMEWORK.get('NUM_PROXIES'),
}))
"""


@override_settings(**PRODUCCION)
class ProduccionTests(TestCase):
    def test_info_responde_200_por_https_con_el_dominio_permitido(self):
        respuesta = self.client.get('/api/info/', **VIA_HTTPS)
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(respuesta.json()['proyecto'], 'SmartConnect')

    def test_ruta_inexistente_responde_404_json(self):
        respuesta = self.client.get('/api/no-existe/', **VIA_HTTPS)
        self.assertEqual(respuesta.status_code, 404)
        self.assertEqual(respuesta['Content-Type'], 'application/json')
        self.assertEqual(respuesta.json(), {'detail': 'El recurso solicitado no existe.'})

    def test_ruta_protegida_sin_token_responde_401(self):
        respuesta = self.client.get('/api/personas/', **VIA_HTTPS)
        self.assertEqual(respuesta.status_code, 401)

    def test_http_redirige_a_https(self):
        respuesta = self.client.get('/api/info/', HTTP_HOST=DOMINIO, HTTP_X_FORWARDED_PROTO='http')
        self.assertEqual(respuesta.status_code, 301)
        self.assertEqual(respuesta['Location'], f'https://{DOMINIO}/api/info/')

    def test_host_no_permitido_responde_400(self):
        with self.assertLogs('django.security.DisallowedHost', 'ERROR'):
            respuesta = self.client.get('/api/info/', HTTP_HOST='otro-dominio.com', HTTP_X_FORWARDED_PROTO='https')
        self.assertEqual(respuesta.status_code, 400)

    def test_admin_sirve_estaticos_seguros_y_cookies_seguras(self):
        respuesta = self.client.get('/admin/login/', **VIA_HTTPS)
        self.assertEqual(respuesta.status_code, 200)
        self.assertTrue(respuesta.cookies['csrftoken']['secure'])


class SettingsDesdeEntornoTests(SimpleTestCase):
    """Carga settings.py en otro proceso, con variables de entorno controladas."""

    def cargar(self, **variables):
        # Todas las variables definidas (aunque sea vacías): el .env local no las pisa.
        entorno = {**os.environ, **{nombre: '' for nombre in VARIABLES}, **variables,
                   'DJANGO_SETTINGS_MODULE': 'config.settings', 'PYTHONIOENCODING': 'utf-8'}
        return subprocess.run([sys.executable, '-c', LEER_SETTINGS], cwd=settings.BASE_DIR, env=entorno,
                              capture_output=True, text=True, encoding='utf-8', timeout=60)

    def test_debug_false_sin_secret_key_no_arranca(self):
        resultado = self.cargar(DEBUG='False')
        self.assertNotEqual(resultado.returncode, 0)
        self.assertIn('ImproperlyConfigured', resultado.stderr)
        self.assertIn('Falta SECRET_KEY', resultado.stderr)

    def test_debug_es_falso_por_defecto(self):
        resultado = self.cargar(SECRET_KEY='x' * 60)
        self.assertEqual(resultado.returncode, 0, resultado.stderr)
        self.assertFalse(json.loads(resultado.stdout)['DEBUG'])

    def test_produccion_lee_listas_https_y_sqlite_por_defecto(self):
        resultado = self.cargar(
            DEBUG='False', SECRET_KEY='x' * 60, ALLOWED_HOSTS=f' {DOMINIO} , www.{DOMINIO},',
            CSRF_TRUSTED_ORIGINS=f'https://{DOMINIO}', SECURE_SSL_REDIRECT='False', SECURE_HSTS_SECONDS='3600',
            CANJE_QR_THROTTLE='5/min',
        )
        self.assertEqual(resultado.returncode, 0, resultado.stderr)
        valores = json.loads(resultado.stdout)
        self.assertEqual(valores['ALLOWED_HOSTS'], [DOMINIO, f'www.{DOMINIO}'])
        self.assertEqual(valores['CSRF_TRUSTED_ORIGINS'], [f'https://{DOMINIO}'])
        self.assertTrue(valores['SECRET_KEY_DESDE_ENTORNO'])
        self.assertEqual(valores['ENGINE'], 'django.db.backends.sqlite3')
        self.assertTrue(valores['DB_NAME'].endswith('db.sqlite3'))
        self.assertEqual(valores['SECURE_PROXY_SSL_HEADER'], ['HTTP_X_FORWARDED_PROTO', 'https'])
        self.assertFalse(valores['SECURE_SSL_REDIRECT'])
        self.assertTrue(valores['SESSION_COOKIE_SECURE'])
        self.assertTrue(valores['CSRF_COOKIE_SECURE'])
        self.assertEqual(valores['SECURE_HSTS_SECONDS'], 3600)
        self.assertEqual(valores['STATICFILES'], 'whitenoise.storage.CompressedManifestStaticFilesStorage')
        # Sin valor por defecto en producción: cargar_demo exige definirla.
        self.assertEqual(valores['SEED_CLAVE_DEMO'], '')
        self.assertEqual(valores['CANJE_QR'], '5/min')
        # El throttle del canje QR toma la IP que agrega nginx, no la que envía el cliente.
        self.assertEqual(valores['NUM_PROXIES'], 1)

    def test_database_url_usa_postgresql(self):
        resultado = self.cargar(DEBUG='True', DATABASE_URL='postgres://usuario:clave@db.ejemplo:5432/smartconnect')
        self.assertEqual(resultado.returncode, 0, resultado.stderr)
        valores = json.loads(resultado.stdout)
        self.assertEqual(valores['ENGINE'], 'django.db.backends.postgresql')
        self.assertEqual((valores['DB_NAME'], valores['DB_HOST']), ('smartconnect', 'db.ejemplo'))

    def test_local_con_debug_true_conserva_los_valores_de_desarrollo(self):
        resultado = self.cargar(DEBUG='True')
        self.assertEqual(resultado.returncode, 0, resultado.stderr)
        valores = json.loads(resultado.stdout)
        self.assertEqual(valores['ALLOWED_HOSTS'], ['127.0.0.1', 'localhost'])
        self.assertFalse(valores['SECRET_KEY_DESDE_ENTORNO'])
        self.assertFalse(valores['SECURE_SSL_REDIRECT'])
        self.assertEqual(valores['SEED_CLAVE_DEMO'], 'Demo1234!')
        self.assertIsNone(valores['NUM_PROXIES'])  # Sin proxy: se usa REMOTE_ADDR.


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class ClaveDemoTests(TestCase):
    @override_settings(SEED_CLAVE_DEMO='')
    def test_cargar_demo_exige_seed_clave_demo(self):
        with self.assertRaisesMessage(CommandError, 'SEED_CLAVE_DEMO'):
            call_command('cargar_demo', verbosity=0)
        self.assertFalse(get_user_model().objects.exists())

    @override_settings(SEED_CLAVE_DEMO='Clave-Servidor-2026')
    def test_cargar_demo_usa_la_clave_del_entorno(self):
        call_command('cargar_demo', verbosity=0)
        staff = get_user_model().objects.get(username='staff')
        self.assertTrue(staff.check_password('Clave-Servidor-2026'))
        self.assertFalse(staff.check_password('Demo1234!'))


class VerificarDespliegueTests(TestCase):
    @override_settings(**PRODUCCION, SECRET_KEY='clave-secreta-de-prueba-' * 3, SECRET_KEY_DESDE_ENTORNO=True,
                       SEED_CLAVE_DEMO='Clave-Servidor-2026', DISPOSITIVO_CLAVE_DEMO='clave-dispositivo-prueba')
    def test_muestra_la_configuracion_sin_revelar_secretos(self):
        salida = StringIO()
        call_command('verificar_despliegue', stdout=salida)
        texto = salida.getvalue()
        self.assertIn('DEBUG: False', texto)
        self.assertIn(f'ALLOWED_HOSTS: {DOMINIO}', texto)
        self.assertIn('Base de datos: SQLite', texto)
        self.assertIn('SECRET_KEY: viene del entorno', texto)
        for secreto in ('clave-secreta-de-prueba', 'Clave-Servidor-2026', 'clave-dispositivo-prueba'):
            self.assertNotIn(secreto, texto)

    @override_settings(DEBUG=True, SECRET_KEY_DESDE_ENTORNO=False)
    def test_avisa_cuando_la_clave_es_la_de_desarrollo(self):
        salida = StringIO()
        call_command('verificar_despliegue', stdout=salida)
        self.assertIn('SECRET_KEY: clave de desarrollo del código', salida.getvalue())
        self.assertIn('DEBUG=True', salida.getvalue())
