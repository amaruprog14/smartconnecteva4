"""Consultas de solo lectura: trabajadores, autorizaciones y credenciales, sobre los datos de cargar_demo."""
from datetime import timedelta
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import override_settings
from django.utils import timezone
from rest_framework.test import APIClient, APITestCase
from accesos.models import AutorizacionAcceso, Credencial, PuntoAcceso
from accesos.reglas import decidir_acceso
from config.pruebas import cliente
from personas.models import Persona
from terrenos.models import Terreno, TrabajadorTerreno

HASHER_RAPIDO = ['django.contrib.auth.hashers.MD5PasswordHasher']
TRABAJADORES = '/api/trabajadores-terreno/'
AUTORIZACIONES = '/api/autorizaciones-acceso/'
CREDENCIALES = '/api/credenciales/'


@override_settings(PASSWORD_HASHERS=HASHER_RAPIDO)
class ConsultasLecturaTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        call_command('cargar_demo', verbosity=0)
        usuario = lambda nombre: get_user_model().objects.get(username=nombre)
        cls.u = {nombre: usuario(nombre) for nombre in ('staff', 'ana', 'diego', 'sofia', 'tomas')}
        cls.u['sin_persona'] = get_user_model().objects.create_user('sin_persona')
        persona = lambda codigo: Persona.objects.get(codigo=codigo)
        cls.ana, cls.diego, cls.carla, cls.pedro, cls.tomas = (
            persona('PER-001'), persona('PER-002'), persona('PER-003'), persona('PER-004'), persona('PER-006'))
        cls.ter = {t.codigo: t for t in Terreno.objects.all()}
        # Fuera de los terrenos de Ana: Carla trabaja en TER-003 (de Diego) y tiene una autorización vencida allí.
        cls.trabajo_carla = TrabajadorTerreno.objects.create(persona=cls.carla, terreno=cls.ter['TER-003'],
                                                             funcion='Jardinera')
        cls.trabajo_pedro = TrabajadorTerreno.objects.create(persona=cls.pedro, terreno=cls.ter['TER-002'],
                                                             funcion='Guardia')
        cls.bosque = PuntoAcceso.objects.get(nombre='Porton El Bosque')
        cls.aut_carla = AutorizacionAcceso.objects.create(persona=cls.carla, punto_acceso=cls.bosque,
                                                          valida_hasta=timezone.now() - timedelta(days=1))
        cls.principal = PuntoAcceso.objects.get(terreno__codigo='TER-001', nombre='Porton principal')

    def get(self, usuario, url):
        """Datos de la respuesta; en un listado (paginado), los registros de la página."""
        response = cliente(self.u[usuario]).get(url)
        self.assertEqual(response.status_code, 200, (url, response.data))
        return response.data['results'] if 'results' in response.data else response.data

    # ------------------------------------------------------------ alcance

    def test_diego_ve_sus_autorizaciones_y_no_la_peatonal(self):
        datos = self.get('diego', AUTORIZACIONES)
        propias = {a['punto_acceso_nombre'] for a in datos if a['persona'] == self.diego.pk}
        self.assertEqual(propias, {'Porton principal', 'Puerta Casa 1', 'Porton de servicio'})
        self.assertNotIn('Puerta peatonal', {a['punto_acceso_nombre'] for a in datos})
        self.assertTrue(all(a['vigente'] for a in datos if a['persona'] == self.diego.pk))
        # Administra TER-003: también ve la autorización (vencida) de Carla allí.
        carla = next(a for a in datos if a['id'] == self.aut_carla.pk)
        self.assertEqual((carla['terreno'], carla['vigente']), (self.ter['TER-003'].pk, False))

    def test_vigente_coincide_con_las_reglas(self):
        ahora = timezone.now()
        for a in self.get('staff', AUTORIZACIONES):
            autorizacion = AutorizacionAcceso.objects.select_related('persona', 'punto_acceso').get(pk=a['id'])
            punto = autorizacion.punto_acceso
            if punto.activo:
                permitido = decidir_acceso(autorizacion.persona, punto, ahora)[0] == 'PERMITIDO'
                self.assertEqual(a['vigente'], permitido, a)

    def test_tomas_ve_su_trabajo_en_ter_001(self):
        datos = self.get('tomas', TRABAJADORES)
        self.assertEqual([(t['persona_nombre'], t['terreno_nombre'], t['funcion'], t['activo']) for t in datos],
                         [('Tomas Muñoz', 'Conjunto Los Aromos', 'Conserje', True)])
        self.assertEqual([a['punto_acceso_nombre'] for a in self.get('tomas', AUTORIZACIONES)], ['Porton principal'])

    def test_ana_ve_trabajadores_y_autorizaciones_solo_de_sus_terrenos(self):
        mios = {self.ter['TER-001'].pk, self.ter['TER-002'].pk}
        trabajadores = self.get('ana', TRABAJADORES)
        self.assertEqual({t['persona_nombre'] for t in trabajadores}, {'Tomas Muñoz', 'Pedro Lagos'})
        self.assertTrue(all(t['terreno'] in mios for t in trabajadores))
        autorizaciones = self.get('ana', AUTORIZACIONES)
        self.assertEqual(len(autorizaciones), 4)  # 3 de Diego y 1 de Tomas, todas en TER-001.
        self.assertTrue(all(a['terreno'] in mios for a in autorizaciones))
        ana = cliente(self.u['ana'])
        self.assertEqual(ana.get(f'{TRABAJADORES}{self.trabajo_carla.pk}/').status_code, 403)
        self.assertEqual(ana.get(f'{AUTORIZACIONES}{self.aut_carla.pk}/').status_code, 403)
        self.assertEqual(ana.get(f'{TRABAJADORES}{self.trabajo_pedro.pk}/').status_code, 200)

    def test_credenciales_solo_propias(self):
        self.assertEqual([c['uid'] for c in self.get('ana', CREDENCIALES)], ['RFID-0001'])
        # Diego tiene su tarjeta activa y la anterior, bloqueada.
        self.assertEqual([c['uid'] for c in self.get('diego', CREDENCIALES)], ['RFID-0002', 'RFID-9002'])
        self.assertEqual(len(self.get('staff', CREDENCIALES)), Credencial.objects.count())
        # Ana administra TER-001, donde vive Diego, pero no ve su credencial.
        credencial_diego = Credencial.objects.get(uid='RFID-0002')
        response = cliente(self.u['ana']).get(f'{CREDENCIALES}{credencial_diego.pk}/')
        self.assertEqual(response.status_code, 403)
        self.assertIn('alcance', response.data['detail'])
        detalle = self.get('diego', f'{CREDENCIALES}{credencial_diego.pk}/')
        self.assertEqual((detalle['uid'], detalle['persona'], detalle['estado']),
                         ('RFID-0002', self.diego.pk, 'ACTIVA'))

    def test_sin_persona_ve_listas_vacias(self):
        for url in (TRABAJADORES, AUTORIZACIONES, CREDENCIALES):
            self.assertEqual(self.get('sin_persona', url), [], url)
        self.assertEqual(self.get('sofia', AUTORIZACIONES), [])
        self.assertEqual(self.get('sofia', TRABAJADORES), [])

    # ------------------------------------------------------------ filtros

    def test_filtros(self):
        staff = 'staff'
        ids = lambda datos: sorted(d['id'] for d in datos)
        self.assertEqual(ids(self.get(staff, f'{TRABAJADORES}?terreno={self.ter["TER-003"].pk}')),
                         [self.trabajo_carla.pk])
        self.assertEqual([t['funcion'] for t in self.get(staff, f'{TRABAJADORES}?persona={self.tomas.pk}')],
                         ['Conserje'])
        self.assertEqual({a['persona'] for a in self.get(staff, f'{AUTORIZACIONES}?persona={self.diego.pk}')},
                         {self.diego.pk})
        self.assertEqual({a['punto_acceso'] for a in self.get(staff, f'{AUTORIZACIONES}?acceso={self.principal.pk}')},
                         {self.principal.pk})
        self.assertEqual(ids(self.get(staff, f'{AUTORIZACIONES}?terreno={self.ter["TER-003"].pk}')),
                         [self.aut_carla.pk])
        AutorizacionAcceso.objects.filter(persona=self.tomas).update(activa=False)
        self.assertEqual([a['persona'] for a in self.get(staff, f'{AUTORIZACIONES}?activa=FALSE')], [self.tomas.pk])
        self.assertNotIn(self.tomas.pk, {a['persona'] for a in self.get(staff, f'{AUTORIZACIONES}?activa=true')})
        Credencial.objects.filter(uid='RFID-0004').update(estado='BLOQUEADA')
        self.assertEqual([c['uid'] for c in self.get(staff, f'{CREDENCIALES}?estado=bloqueada')],
                         ['RFID-0004', 'RFID-9002'])
        self.assertEqual(len(self.get(staff, f'{CREDENCIALES}?estado=ACTIVA')), 5)
        # Los filtros no amplían el alcance.
        self.assertEqual(self.get('ana', f'{TRABAJADORES}?terreno={self.ter["TER-003"].pk}'), [])
        self.assertEqual(self.get('ana', f'{AUTORIZACIONES}?persona={self.carla.pk}'), [])

    def test_valores_invalidos_responden_400(self):
        staff = cliente(self.u['staff'])
        for url, campo in [
            (f'{TRABAJADORES}?terreno=abc', 'terreno'), (f'{TRABAJADORES}?persona=-1', 'persona'),
            (f'{AUTORIZACIONES}?persona=x', 'persona'), (f'{AUTORIZACIONES}?acceso=', 'acceso'),
            (f'{AUTORIZACIONES}?terreno=1.5', 'terreno'), (f'{AUTORIZACIONES}?activa=quizas', 'activa'),
            (f'{CREDENCIALES}?estado=PERDIDA', 'estado'), (f'{CREDENCIALES}?estado=SUSPENDIDA', 'estado'),
        ]:
            response = staff.get(url)
            self.assertEqual(response.status_code, 400, url)
            self.assertIn(campo, response.data, url)

    # ------------------------------------------------------------ métodos y autenticación

    def test_sin_token_responde_401(self):
        for url in (TRABAJADORES, AUTORIZACIONES, CREDENCIALES):
            self.assertEqual(APIClient().get(url).status_code, 401, url)

    def test_solo_lectura_405(self):
        antes = (TrabajadorTerreno.objects.count(), AutorizacionAcceso.objects.count(), Credencial.objects.count())
        staff = cliente(self.u['staff'])
        detalles = {TRABAJADORES: self.trabajo_carla.pk, AUTORIZACIONES: self.aut_carla.pk,
                    CREDENCIALES: Credencial.objects.get(uid='RFID-0002').pk}
        for url, pk in detalles.items():
            self.assertEqual(staff.post(url, {}, format='json').status_code, 405, url)
            self.assertEqual(staff.put(f'{url}{pk}/', {}, format='json').status_code, 405, url)
            self.assertEqual(staff.patch(f'{url}{pk}/', {}, format='json').status_code, 405, url)
            self.assertEqual(staff.delete(f'{url}{pk}/').status_code, 405, url)
        self.assertEqual(
            (TrabajadorTerreno.objects.count(), AutorizacionAcceso.objects.count(), Credencial.objects.count()), antes)
