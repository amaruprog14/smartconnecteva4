"""Pruebas del endpoint informativo y de los errores HTTP JSON."""
from django.test import Client, TestCase, override_settings
from django.urls import path
from rest_framework.test import APIClient
from config.pruebas import cliente, crear_escenario


def vista_que_falla(request):
    raise RuntimeError('Error de prueba')


urlpatterns = [path('fallo-temporal/', vista_que_falla)]
handler500 = 'config.views.error_500'


class InfoYEstatusHttpTests(TestCase):
    def test_info_es_publico_con_token_invalido_y_entrega_el_objeto_exactamente(self):
        esperado = {
            'autor': ['Amaru Marin', 'Sebastian Alzao'],
            'asignatura': 'Programación Back End',
            'proyecto': 'SmartConnect',
            'descripcion': (
                'Control de accesos a terrenos y conjuntos residenciales mediante UID, móvil y QR, '
                'con historial; la apertura es simulada.'
            ),
            'version': '1.0',
        }
        cliente_api = APIClient()

        respuesta = cliente_api.get('/api/info/')
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(respuesta.json(), esperado)
        self.assertEqual(cliente_api.get(
            '/api/info/', HTTP_AUTHORIZATION='Bearer token-invalido',
        ).status_code, 200)

    def test_info_rechaza_metodos_distintos_de_get(self):
        respuesta = APIClient().post('/api/info/', {}, format='json')
        self.assertEqual(respuesta.status_code, 405)
        self.assertEqual(respuesta['Content-Type'], 'application/json')

    @override_settings(DEBUG=False)
    def test_ruta_inexistente_responde_json_con_o_sin_token(self):
        cliente_api = APIClient()

        for headers in ({}, {'HTTP_AUTHORIZATION': 'Bearer token-invalido'}):
            respuesta = cliente_api.get('/api/ruta-que-no-existe/', **headers)
            self.assertEqual(respuesta.status_code, 404)
            self.assertEqual(respuesta['Content-Type'], 'application/json')
            self.assertEqual(respuesta.json(), {'detail': 'El recurso solicitado no existe.'})

    @override_settings(DEBUG=False)
    def test_no_cambia_el_404_de_objeto_ni_el_de_paginacion_y_info_sigue_publico(self):
        escenario = crear_escenario()
        cliente_api = cliente(escenario.u_staff)

        objeto = cliente_api.get('/api/personas/99999/')
        self.assertEqual(objeto.status_code, 404)
        self.assertEqual(objeto['Content-Type'], 'application/json')
        self.assertIn('detail', objeto.json())

        pagina = cliente_api.get('/api/personas/?page=999')
        self.assertEqual(pagina.status_code, 404)
        self.assertEqual(pagina.json(), {'detail': 'Página inválida.'})

        info = APIClient().get('/api/info/')
        self.assertEqual(info.status_code, 200)

    @override_settings(DEBUG=False, ROOT_URLCONF=__name__)
    def test_error_500_responde_json(self):
        # El error queda registrado en consola (journalctl en el servidor); aquí se captura.
        with self.assertLogs('django.request', 'ERROR'):
            respuesta = Client(raise_request_exception=False).get('/fallo-temporal/')
        self.assertEqual(respuesta.status_code, 500)
        self.assertEqual(respuesta['Content-Type'], 'application/json')
        self.assertEqual(respuesta.json(), {'detail': 'Error interno del servidor.'})
