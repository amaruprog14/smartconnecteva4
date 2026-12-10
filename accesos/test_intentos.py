"""Acceso por móvil: POST /api/accesos/movil/ (ruta oficial) y su alias POST /api/intentos-acceso/."""
from datetime import timedelta
from django.contrib.auth import get_user_model
from django.test import override_settings
from django.utils import timezone
from rest_framework.test import APIClient, APITestCase
from accesos.models import Credencial, IntentoAcceso
from config.pruebas import agregar_control_accesos, cliente, crear_escenario

HASHER_RAPIDO = ['django.contrib.auth.hashers.MD5PasswordHasher']


class AccesoMovilTests(APITestCase):
    URL = '/api/accesos/movil/'

    def setUp(self):
        self.e = agregar_control_accesos(crear_escenario())

    def intentar(self, usuario, punto):
        return cliente(usuario).post(self.URL, {'acceso': punto.pk}, format='json')

    def assertIntento(self, response, persona, punto, resultado, motivo, descripcion):
        """201, respuesta completa y una fila guardada con lo que calculó el servidor."""
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(IntentoAcceso.objects.count(), 1)
        intento = IntentoAcceso.objects.get()
        self.assertEqual(
            (intento.persona, intento.punto_acceso, intento.medio, intento.resultado, intento.motivo,
             intento.contexto_proximidad),
            (persona, punto, 'movil', resultado, motivo, 'simulada'),
        )
        self.assertLess(abs(timezone.now() - intento.fecha_hora), timedelta(seconds=10))
        datos = response.data
        self.assertEqual(
            {k: datos[k] for k in ('id', 'acceso', 'acceso_nombre', 'terreno', 'persona', 'persona_nombre',
                                    'medio', 'credencial', 'resultado', 'motivo', 'motivo_descripcion',
                                    'contexto_proximidad')},
            {'id': intento.pk, 'acceso': punto.pk, 'acceso_nombre': punto.nombre, 'terreno': punto.terreno_id,
             'persona': persona.pk, 'persona_nombre': str(persona), 'medio': 'movil', 'credencial': None,
             'resultado': resultado, 'motivo': motivo, 'motivo_descripcion': descripcion,
             'contexto_proximidad': 'simulada'},
        )
        self.assertIn('fecha_hora', datos)
        # Por móvil no hay credencial ni datos del lector.
        self.assertEqual((intento.credencial, intento.uid_recibido, intento.estado_dispositivo), (None, None, None))

    def assertSinCambios(self, response, codigo):
        self.assertEqual(response.status_code, codigo, getattr(response, 'data', None))
        self.assertFalse(IntentoAcceso.objects.exists())

    def test_residente_autorizado_permitido(self):
        self.assertIntento(self.intentar(self.e.u_diego, self.e.p1), self.e.diego, self.e.p1,
                           'PERMITIDO', 'AUTORIZADO', 'Autorización vigente')

    def test_residente_en_acceso_sin_autorizacion_denegado(self):
        self.assertIntento(self.intentar(self.e.u_diego, self.e.p4), self.e.diego, self.e.p4,
                           'DENEGADO', 'SIN_AUTORIZACION', 'Sin autorización para este acceso')

    def test_trabajador_sin_vivienda_autorizado_permitido(self):
        self.assertFalse(self.e.tomas.participaciones.exists())
        self.assertIntento(self.intentar(self.e.u_tomas, self.e.p1), self.e.tomas, self.e.p1,
                           'PERMITIDO', 'AUTORIZADO', 'Autorización vigente')

    def test_autorizacion_inactiva(self):
        self.e.aut_diego_p1.activa = False
        self.e.aut_diego_p1.save()
        self.assertIntento(self.intentar(self.e.u_diego, self.e.p1), self.e.diego, self.e.p1,
                           'DENEGADO', 'AUTORIZACION_INACTIVA', 'Autorización inactiva')

    def test_autorizacion_fuera_de_vigencia(self):
        self.e.aut_diego_p1.valida_desde = timezone.now() + timedelta(days=1)
        self.e.aut_diego_p1.save()
        self.assertIntento(self.intentar(self.e.u_diego, self.e.p1), self.e.diego, self.e.p1,
                           'DENEGADO', 'AUTORIZACION_FUERA_DE_VIGENCIA', 'Autorización fuera de su vigencia')

    def test_punto_inactivo(self):
        self.assertIntento(self.intentar(self.e.u_diego, self.e.p5), self.e.diego, self.e.p5,
                           'DENEGADO', 'ACCESO_INACTIVO', 'Acceso inactivo')

    def test_punto_inexistente_responde_404(self):
        response = cliente(self.e.u_diego).post(self.URL, {'acceso': 999999}, format='json')
        self.assertSinCambios(response, 404)
        self.assertIn('no existe', response.data['detail'])

    def test_body_invalido_responde_400(self):
        diego = cliente(self.e.u_diego)
        for body in ({}, {'acceso': 'abc'}, {'acceso': None}, {'acceso': 1.5}, {'acceso': 2 ** 40}):
            response = diego.post(self.URL, body, format='json')
            self.assertSinCambios(response, 400)
            self.assertIn('acceso', response.data, body)
        for body in ([1], 'texto', 5):
            response = diego.post(self.URL, body, format='json')
            self.assertSinCambios(response, 400)
            self.assertIn('objeto JSON', response.data['detail'])

    def test_campos_calculados_por_el_servidor_responden_400(self):
        diego = cliente(self.e.u_diego)
        credencial = Credencial.objects.create(uid='RFID-TEST', persona=self.e.diego)
        for extra in ({'persona': self.e.ana.pk}, {'resultado': 'PERMITIDO'}, {'motivo': 'AUTORIZADO'},
                      {'fecha_hora': '2026-01-01T00:00:00Z'}, {'medio': 'movil'}, {'medio': 'uid'},
                      {'credencial': credencial.pk}, {'uid_recibido': 'RFID-TEST'},
                      {'estado_dispositivo': 'ABIERTO'}, {'contexto_proximidad': 'cerca'}):
            response = diego.post(self.URL, {'acceso': self.e.p4.pk, **extra}, format='json')
            self.assertSinCambios(response, 400)
            self.assertIn('Estos campos los calcula el servidor', response.data['detail'])
            self.assertIn(next(iter(extra)), response.data['detail'])

    def test_cualquier_otro_campo_responde_400(self):
        diego = cliente(self.e.u_diego)
        for extra in ({'uid': 'RFID-0002'}, {'acceso_id': 1}, {'Acceso': 1}, {'comentario': 'hola'}):
            response = diego.post(self.URL, {'acceso': self.e.p1.pk, **extra}, format='json')
            self.assertSinCambios(response, 400)
            self.assertIn('Campos no permitidos', response.data['detail'])
            self.assertIn(next(iter(extra)), response.data['detail'])
        # Un campo calculado y uno desconocido a la vez: el mensaje nombra los dos.
        response = diego.post(self.URL, {'acceso': self.e.p1.pk, 'persona': 1, 'x': 1}, format='json')
        self.assertSinCambios(response, 400)
        self.assertIn('persona', response.data['detail'])
        self.assertIn('Campos no permitidos: x', response.data['detail'])

    def test_sin_token_o_token_invalido_responde_401(self):
        self.assertSinCambios(APIClient().post(self.URL, {'acceso': self.e.p1.pk}, format='json'), 401)
        self.assertSinCambios(APIClient().post(self.URL, {'x': 'body invalido'}, format='json'), 401)
        anonimo = APIClient(HTTP_AUTHORIZATION='Bearer token-falso')
        self.assertSinCambios(anonimo.post(self.URL, {'acceso': self.e.p1.pk}, format='json'), 401)

    def test_cuenta_sin_persona_responde_403(self):
        for usuario in (self.e.u_sin_persona, self.e.u_staff):
            response = self.intentar(usuario, self.e.p1)
            self.assertSinCambios(response, 403)
            self.assertIn('persona', response.data['detail'])
        # El 403 va antes que la validación del body.
        self.assertSinCambios(cliente(self.e.u_staff).post(self.URL, {}, format='json'), 403)


class AliasIntentosAccesoTests(AccesoMovilTests):
    """POST /api/intentos-acceso/ delega en el mismo código: las mismas pruebas deben pasar."""
    URL = '/api/intentos-acceso/'


@override_settings(PASSWORD_HASHERS=HASHER_RAPIDO)
class AccesoMovilConJWTTests(APITestCase):
    def test_login_real_y_metodos(self):
        e = agregar_control_accesos(crear_escenario())
        e.u_diego.set_password('Clave-de-prueba-1')
        e.u_diego.save()
        access = self.client.post('/api/token/', {'username': 'diego', 'password': 'Clave-de-prueba-1'},
                                  format='json').data['access']
        jwt = APIClient(HTTP_AUTHORIZATION=f'Bearer {access}')
        response = jwt.post('/api/accesos/movil/', {'acceso': e.p1.pk}, format='json')
        self.assertEqual((response.status_code, response.data['persona'], response.data['resultado']),
                         (201, e.diego.pk, 'PERMITIDO'))
        # La operación solo acepta POST; el historial se consulta en GET /api/intentos-acceso/.
        self.assertEqual(jwt.get('/api/accesos/movil/').status_code, 405)
        historial = jwt.get('/api/intentos-acceso/').data
        self.assertEqual([i['id'] for i in historial['results']], [response.data['id']])
        self.assertEqual(get_user_model().objects.get(username='diego').persona, e.diego)
