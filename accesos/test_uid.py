"""Acceso por UID: POST /api/accesos/uid/ desde un lector autenticado con X-Dispositivo-Clave."""
from io import StringIO
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.db.models import ProtectedError
from django.test import TestCase, override_settings
from rest_framework.test import APIClient, APITestCase
from accesos.models import Credencial, Dispositivo, IntentoAcceso
from config.pruebas import agregar_control_accesos, crear_escenario

HASHER_RAPIDO = ['django.contrib.auth.hashers.MD5PasswordHasher']
URL = '/api/accesos/uid/'
CLAVE = 'clave-de-prueba-del-lector'


def lector(clave=CLAVE, **extra):
    return APIClient(HTTP_X_DISPOSITIVO_CLAVE=clave, **extra)


class AccesoUidTests(APITestCase):
    def setUp(self):
        e = self.e = agregar_control_accesos(crear_escenario())
        # Lector en P1 (portón común de T1): Diego y Tomas están autorizados allí; Sofia no.
        self.dispositivo = Dispositivo(nombre='Lector portón', punto_acceso=e.p1)
        self.dispositivo.establecer_clave(CLAVE)
        self.dispositivo.save()
        Estado = Credencial.Estado
        self.c_diego = Credencial.objects.create(uid='UID-DIEGO', persona=e.diego)
        self.c_tomas = Credencial.objects.create(uid='UID-TOMAS', persona=e.tomas)
        self.c_sofia = Credencial.objects.create(uid='UID-SOFIA', persona=e.sofia)
        self.c_bloqueada = Credencial.objects.create(uid='UID-DIEGO-VIEJA', persona=e.diego, estado=Estado.BLOQUEADA)
        self.c_revocada = Credencial.objects.create(uid='UID-TOMAS-VIEJA', persona=e.tomas, estado=Estado.REVOCADA)

    def leer(self, uid, **extra):
        return lector().post(URL, {'uid': uid, **extra}, format='json')

    def assertIntento(self, response, credencial, persona, resultado, motivo):
        """201 y una fila con medio uid, la credencial, su titular, el uid recibido y estado simulado."""
        self.assertEqual(response.status_code, 201, response.data)
        intento = IntentoAcceso.objects.get()
        uid = response.data['uid_recibido']
        self.assertEqual(
            (intento.punto_acceso, intento.medio, intento.credencial, intento.persona, intento.uid_recibido,
             intento.estado_dispositivo, intento.resultado, intento.motivo, intento.contexto_proximidad),
            (self.e.p1, 'uid', credencial, persona, uid, 'simulado', resultado, motivo, None),
        )
        datos = response.data
        self.assertEqual(
            (datos['id'], datos['acceso'], datos['medio'], datos['credencial'], datos['persona'], datos['resultado'],
             datos['motivo'], datos['motivo_descripcion'], datos['estado_dispositivo']),
            (intento.pk, self.e.p1.pk, 'uid', credencial.pk if credencial else None, persona.pk if persona else None,
             resultado, motivo, intento.get_motivo_display(), 'simulado'),
        )

    def assertSinCambios(self, response, codigo):
        self.assertEqual(response.status_code, codigo, getattr(response, 'data', None))
        self.assertFalse(IntentoAcceso.objects.exists())

    # ------------------------------------------------------------ decisiones

    def test_credencial_activa_y_titular_autorizado_permitido(self):
        self.assertIntento(self.leer('UID-DIEGO'), self.c_diego, self.e.diego, 'PERMITIDO', 'AUTORIZADO')

    def test_trabajador_sin_vivienda_permitido(self):
        self.assertFalse(self.e.tomas.participaciones.exists())
        self.assertIntento(self.leer('UID-TOMAS'), self.c_tomas, self.e.tomas, 'PERMITIDO', 'AUTORIZADO')

    def test_credencial_bloqueada_o_revocada_denegada_con_su_titular(self):
        # Diego está autorizado en P1: el rechazo es por la credencial, no por la persona.
        self.assertIntento(self.leer('UID-DIEGO-VIEJA'), self.c_bloqueada, self.e.diego,
                           'DENEGADO', 'CREDENCIAL_INACTIVA')
        IntentoAcceso.objects.all().delete()
        self.assertIntento(self.leer('UID-TOMAS-VIEJA'), self.c_revocada, self.e.tomas,
                           'DENEGADO', 'CREDENCIAL_INACTIVA')

    def test_titular_sin_permiso_denegado(self):
        self.assertIntento(self.leer('UID-SOFIA'), self.c_sofia, self.e.sofia, 'DENEGADO', 'SIN_AUTORIZACION')

    def test_uid_desconocido_denegado_sin_persona(self):
        response = self.leer('UID-QUE-NO-EXISTE')
        self.assertIntento(response, None, None, 'DENEGADO', 'CREDENCIAL_DESCONOCIDA')
        self.assertEqual((response.data['persona_nombre'], response.data['uid_recibido']), (None, 'UID-QUE-NO-EXISTE'))

    def test_las_reglas_del_punto_y_la_autorizacion_siguen_valiendo(self):
        self.e.aut_diego_p1.activa = False
        self.e.aut_diego_p1.save()
        self.assertIntento(self.leer('UID-DIEGO'), self.c_diego, self.e.diego, 'DENEGADO', 'AUTORIZACION_INACTIVA')
        IntentoAcceso.objects.all().delete()
        self.e.p1.activo = False
        self.e.p1.save()
        self.assertIntento(self.leer('UID-TOMAS'), self.c_tomas, self.e.tomas, 'DENEGADO', 'ACCESO_INACTIVO')

    def test_acceso_en_el_body_debe_ser_el_del_dispositivo(self):
        response = self.leer('UID-DIEGO', acceso=self.e.p4.pk)
        self.assertSinCambios(response, 400)
        self.assertIn('No corresponde al punto de este dispositivo', response.data['acceso'])
        self.assertSinCambios(self.leer('UID-DIEGO', acceso=999999), 400)
        self.assertIntento(self.leer('UID-DIEGO', acceso=self.e.p1.pk), self.c_diego, self.e.diego,
                           'PERMITIDO', 'AUTORIZADO')

    def test_body_invalido_responde_400(self):
        for body in ({}, {'uid': ''}, {'uid': '   '}, {'uid': 'X' * 65}, {'uid': None}, {'uid': 'UID-DIEGO', 'acceso': 'x'}):
            self.assertSinCambios(lector().post(URL, body, format='json'), 400)
        for extra in ({'persona': self.e.ana.pk}, {'resultado': 'PERMITIDO'}, {'estado_dispositivo': 'ABIERTO'},
                      {'medio': 'uid'}, {'dispositivo': 1}):
            response = self.leer('UID-DIEGO', **extra)
            self.assertSinCambios(response, 400)
            self.assertIn(next(iter(extra)), response.data['detail'])
        self.assertSinCambios(lector().post(URL, ['UID-DIEGO'], format='json'), 400)

    # ------------------------------------------------------------ autenticación del dispositivo

    def test_sin_clave_o_con_clave_invalida_responde_401(self):
        for cliente_api in (APIClient(), lector(''), lector('clave-incorrecta'), lector(CLAVE + ' x')):
            response = cliente_api.post(URL, {'uid': 'UID-DIEGO'}, format='json')
            self.assertSinCambios(response, 401)
            self.assertEqual(response['Content-Type'], 'application/json')
            self.assertIn('detail', response.json())
        # El 401 va antes que la validación del body.
        self.assertSinCambios(APIClient().post(URL, {}, format='json'), 401)

    def test_dispositivo_inactivo_responde_401(self):
        self.dispositivo.activo = False
        self.dispositivo.save()
        response = self.leer('UID-DIEGO')
        self.assertSinCambios(response, 401)
        self.assertIn('inactivo', response.data['detail'])

    @override_settings(PASSWORD_HASHERS=HASHER_RAPIDO)
    def test_jwt_de_residente_no_sirve(self):
        # Un JWT real (de un residente o del staff) no autentica en la ruta del lector.
        for usuario in (self.e.u_diego, self.e.u_staff):
            usuario.set_password('Clave-de-prueba-1')
            usuario.save()
            access = self.client.post('/api/token/', {'username': usuario.username, 'password': 'Clave-de-prueba-1'},
                                      format='json').data['access']
            jwt = APIClient(HTTP_AUTHORIZATION=f'Bearer {access}')
            self.assertSinCambios(jwt.post(URL, {'uid': 'UID-DIEGO'}, format='json'), 401)
        # Y la clave del lector no sirve en las rutas con JWT.
        self.assertEqual(lector().get('/api/intentos-acceso/').status_code, 401)
        self.assertSinCambios(lector().post('/api/accesos/movil/', {'acceso': self.e.p1.pk}, format='json'), 401)

    def test_solo_post(self):
        self.assertEqual(lector().get(URL).status_code, 405)

    # ------------------------------------------------------------ historial

    def test_el_historial_muestra_los_intentos_por_uid(self):
        self.leer('UID-DIEGO')
        self.leer('UID-QUE-NO-EXISTE')
        ana = APIClient()
        ana.force_authenticate(self.e.u_ana)  # Administra T1: ve los dos, también el que no tiene persona.
        datos = ana.get('/api/intentos-acceso/?ordering=id').data
        self.assertEqual([(i['medio'], i['uid_recibido'], i['persona']) for i in datos['results']],
                         [('uid', 'UID-DIEGO', self.e.diego.pk), ('uid', 'UID-QUE-NO-EXISTE', None)])
        self.assertEqual(ana.get('/api/intentos-acceso/?ordering=-medio').status_code, 200)


class DispositivoModeloTests(TestCase):
    def setUp(self):
        self.e = crear_escenario()

    def test_la_clave_no_se_guarda_en_texto_plano(self):
        dispositivo = Dispositivo(nombre='Lector', punto_acceso=self.e.p1)
        clave = dispositivo.generar_clave()
        dispositivo.save()
        dispositivo.refresh_from_db()
        self.assertGreaterEqual(len(clave), 30)
        self.assertNotIn(clave, dispositivo.clave_hash)
        self.assertEqual(len(dispositivo.clave_hash), 64)
        self.assertTrue(dispositivo.verificar_clave(clave))
        self.assertFalse(dispositivo.verificar_clave(clave + 'x'))
        self.assertEqual(Dispositivo.por_clave(clave), dispositivo)
        self.assertIsNone(Dispositivo.por_clave('otra'))
        # Dos claves generadas nunca coinciden.
        self.assertNotEqual(Dispositivo(nombre='Otro', punto_acceso=self.e.p1).generar_clave(), clave)

    def test_validaciones_y_protect(self):
        dispositivo = Dispositivo(nombre='Ab', punto_acceso=self.e.p1, mac='zz')
        dispositivo.generar_clave()
        with self.assertRaises(Exception) as error:
            dispositivo.full_clean()
        self.assertEqual(set(error.exception.message_dict), {'nombre', 'mac'})
        dispositivo.nombre, dispositivo.mac = 'Lector', 'AA:BB:CC:DD:EE:FF'
        dispositivo.full_clean()
        dispositivo.save()
        with self.assertRaises(ProtectedError):
            self.e.p1.delete()


class DispositivoAdminTests(TestCase):
    def setUp(self):
        self.e = crear_escenario()
        self.e.u_staff.is_superuser = True
        self.e.u_staff.save()
        self.client.force_login(self.e.u_staff)

    def mensajes(self, response):
        return [str(m) for m in response.context['messages']]

    def test_crear_muestra_la_clave_una_vez_y_la_accion_la_cambia(self):
        base = '/admin/accesos/dispositivo/'
        response = self.client.post(f'{base}add/', {'nombre': 'Lector nuevo', 'punto_acceso': self.e.p1.pk,
                                                     'mac': '', 'activo': 'on'}, follow=True)
        dispositivo = Dispositivo.objects.get()
        self.assertIsNone(dispositivo.mac)
        mensaje = next(m for m in self.mensajes(response) if 'Clave de' in m)
        clave = mensaje.split(': ', 1)[1].split(' . ')[0]
        self.assertTrue(dispositivo.verificar_clave(clave))
        # La lista ya no muestra la clave.
        self.assertNotContains(self.client.get(base), clave)
        response = self.client.post(base, {'action': 'generar_nueva_clave', '_selected_action': [dispositivo.pk]},
                                    follow=True)
        nueva = next(m for m in self.mensajes(response) if 'Clave de' in m).split(': ', 1)[1].split(' . ')[0]
        dispositivo.refresh_from_db()
        self.assertNotEqual(nueva, clave)
        self.assertTrue(dispositivo.verificar_clave(nueva))
        self.assertFalse(dispositivo.verificar_clave(clave))  # La clave anterior deja de servir.


@override_settings(PASSWORD_HASHERS=HASHER_RAPIDO)
class DispositivosDemoTests(TestCase):
    def test_con_variable_de_entorno_las_claves_son_fijas(self):
        with self.settings(DISPOSITIVO_CLAVE_DEMO='demo-lector'):
            salida = StringIO()
            call_command('cargar_demo', stdout=salida)
            call_command('cargar_demo', stdout=salida)
        self.assertNotIn('Clave nueva', salida.getvalue())
        self.assertNotIn('demo-lector', salida.getvalue())  # La clave de la variable no se imprime.
        self.assertEqual(Dispositivo.objects.count(), 2)
        principal = Dispositivo.por_clave('demo-lector-principal')
        peatonal = Dispositivo.por_clave('demo-lector-peatonal')
        self.assertEqual((principal.punto_acceso.nombre, peatonal.punto_acceso.nombre),
                         ('Porton principal', 'Puerta peatonal'))
        self.assertEqual({principal.punto_acceso.terreno.codigo, peatonal.punto_acceso.terreno.codigo}, {'TER-001'})
        self.assertIsNone(Dispositivo.por_clave('demo-lector'))
        # El caso permitido y el denegado de la demo, con las credenciales sembradas.
        cliente_lector = lector('demo-lector-principal')
        self.assertEqual(cliente_lector.post(URL, {'uid': 'RFID-0002'}, format='json').data['resultado'], 'PERMITIDO')
        bloqueada = cliente_lector.post(URL, {'uid': 'RFID-9002'}, format='json').data
        self.assertEqual((bloqueada['resultado'], bloqueada['motivo'], bloqueada['persona_nombre']),
                         ('DENEGADO', 'CREDENCIAL_INACTIVA', 'Diego Soto'))

    def test_sin_variable_la_clave_se_genera_y_se_muestra_una_vez(self):
        with self.settings(DISPOSITIVO_CLAVE_DEMO=''):
            primera, segunda = StringIO(), StringIO()
            call_command('cargar_demo', stdout=primera)
            call_command('cargar_demo', stdout=segunda)
        lineas = [l for l in primera.getvalue().splitlines() if 'Clave nueva' in l]
        self.assertEqual(len(lineas), 2)
        self.assertNotIn('Clave nueva', segunda.getvalue())
        clave = lineas[0].split(': ', 1)[1].split(' . ')[0]
        self.assertEqual(Dispositivo.por_clave(clave).nombre, 'Lector Porton principal')  # Se conserva.
        self.assertEqual(Dispositivo.objects.count(), 2)

    def test_credenciales_de_la_demo(self):
        call_command('cargar_demo', verbosity=0)
        Credencial.objects.filter(uid='RFID-0002').update(estado='REVOCADA')
        call_command('cargar_demo', verbosity=0)  # Restablece la credencial de Diego.
        diego = get_user_model().objects.get(username='diego').persona
        self.assertEqual(Credencial.objects.get(uid='RFID-0002').estado, 'ACTIVA')
        bloqueada = Credencial.objects.get(uid='RFID-9002')
        self.assertEqual((bloqueada.persona, bloqueada.estado), (diego, 'BLOQUEADA'))
        self.assertTrue(diego.autorizaciones.filter(punto_acceso__nombre='Porton principal').exists())
