from datetime import timedelta
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APITestCase
from accesos.models import AutorizacionAcceso, Credencial, IntentoAcceso, PuntoAcceso
from accesos.reglas import decidir_acceso
from config.pruebas import cliente, crear_escenario, ids
from personas.models import Persona
from terrenos.models import Terreno, TrabajadorTerreno


class PuntosAccesoTests(APITestCase):
    def setUp(self):
        self.e = crear_escenario()
        self.ana = cliente(self.e.u_ana)

    def test_crud_del_administrador_del_terreno(self):
        comun = self.ana.post('/api/puntos-acceso/', {
            'terreno': self.e.t1.pk, 'nombre': 'Porton sur', 'tipo': 'PORTON',
        }, format='json')
        self.assertEqual(comun.status_code, 201)
        punto = PuntoAcceso.objects.get(pk=comun.data['id'])
        self.assertEqual((punto.terreno, punto.vivienda, punto.activo), (self.e.t1, None, True))

        privado = self.ana.post('/api/puntos-acceso/', {
            'terreno': self.e.t1.pk, 'vivienda': self.e.v1.pk, 'nombre': 'Puerta trasera', 'tipo': 'PUERTA',
        }, format='json')
        self.assertEqual(privado.status_code, 201)
        self.assertEqual(PuntoAcceso.objects.get(pk=privado.data['id']).vivienda, self.e.v1)

        url = f'/api/puntos-acceso/{punto.pk}/'
        self.assertEqual(self.ana.get(url).status_code, 200)
        self.assertEqual(self.ana.put(url, {'terreno': self.e.t2.pk, 'vivienda': None, 'nombre': 'Porton T2',
                                            'tipo': 'PORTON', 'activo': True}, format='json').status_code, 200)
        self.assertEqual(self.ana.patch(url, {'activo': False}, format='json').status_code, 200)
        punto.refresh_from_db()
        self.assertEqual((punto.terreno, punto.nombre, punto.activo), (self.e.t2, 'Porton T2', False))
        self.assertEqual(self.ana.delete(url).status_code, 204)
        self.assertEqual(self.ana.get(url).status_code, 404)

    def test_vivienda_de_otro_terreno_responde_400(self):
        antes = PuntoAcceso.objects.count()
        response = self.ana.post('/api/puntos-acceso/', {
            'terreno': self.e.t1.pk, 'vivienda': self.e.v3.pk, 'nombre': 'Invalido', 'tipo': 'PUERTA',
        }, format='json')
        self.assertEqual(response.status_code, 400)
        self.assertIn('vivienda', response.data)
        self.assertEqual(PuntoAcceso.objects.count(), antes)
        # En PATCH también: P2 es de V1 (T1) y no puede pasar a T2 sin cambiar su vivienda.
        response = self.ana.patch(f'/api/puntos-acceso/{self.e.p2.pk}/', {'terreno': self.e.t2.pk}, format='json')
        self.assertEqual(response.status_code, 400)
        self.e.p2.refresh_from_db()
        self.assertEqual(self.e.p2.terreno, self.e.t1)

    def test_listado_filtrado_por_alcance(self):
        e = self.e
        self.assertEqual(ids(self.ana.get('/api/puntos-acceso/')), [e.p1.pk, e.p2.pk])
        # Diego vive en V1, pero solo ve los puntos del terreno que administra.
        self.assertEqual(ids(cliente(e.u_diego).get('/api/puntos-acceso/')), [e.p3.pk])
        self.assertEqual(cliente(e.u_sofia).get('/api/puntos-acceso/').data['results'], [])

    def test_punto_ajeno_responde_403_sin_cambios(self):
        diego = cliente(self.e.u_diego)
        self.assertEqual(diego.get(f'/api/puntos-acceso/{self.e.p1.pk}/').status_code, 403)
        self.assertEqual(diego.patch(f'/api/puntos-acceso/{self.e.p1.pk}/', {'activo': False},
                                     format='json').status_code, 403)
        self.assertEqual(diego.delete(f'/api/puntos-acceso/{self.e.p1.pk}/').status_code, 403)
        antes = PuntoAcceso.objects.count()
        self.assertEqual(diego.post('/api/puntos-acceso/', {
            'terreno': self.e.t1.pk, 'nombre': 'Intruso', 'tipo': 'PUERTA',
        }, format='json').status_code, 403)
        self.assertEqual(cliente(self.e.u_sofia).post('/api/puntos-acceso/', {
            'terreno': self.e.t1.pk, 'nombre': 'Intruso', 'tipo': 'PUERTA',
        }, format='json').status_code, 403)
        self.assertEqual(PuntoAcceso.objects.count(), antes)
        self.e.p1.refresh_from_db()
        self.assertTrue(self.e.p1.activo)


class HistorialProtegidoTests(APITestCase):
    """PROTECT en IntentoAcceso: el historial no se pierde al borrar personas o puntos."""

    def setUp(self):
        self.e = crear_escenario()
        self.staff = cliente(self.e.u_staff)
        IntentoAcceso.objects.create(persona=self.e.sofia, punto_acceso=self.e.p1, resultado='DENEGADO',
                                     motivo='SIN_AUTORIZACION')

    def test_persona_con_intentos_responde_409(self):
        response = self.staff.delete(f'/api/personas/{self.e.sofia.pk}/')
        self.assertEqual(response.status_code, 409)
        self.assertIn('historial', response.data['detail'])
        self.assertTrue(Persona.objects.filter(pk=self.e.sofia.pk).exists())
        self.assertEqual(IntentoAcceso.objects.count(), 1)

    def test_punto_con_intentos_responde_409(self):
        AutorizacionAcceso.objects.create(persona=self.e.sofia, punto_acceso=self.e.p1)
        response = cliente(self.e.u_ana).delete(f'/api/puntos-acceso/{self.e.p1.pk}/')
        self.assertEqual(response.status_code, 409)
        self.assertIn('historial', response.data['detail'])
        self.assertTrue(PuntoAcceso.objects.filter(pk=self.e.p1.pk).exists())
        self.assertEqual((IntentoAcceso.objects.count(), AutorizacionAcceso.objects.count()), (1, 1))

    def test_sin_intentos_se_borran_autorizaciones_y_trabajos_en_cascada(self):
        AutorizacionAcceso.objects.create(persona=self.e.carla, punto_acceso=self.e.p3)
        TrabajadorTerreno.objects.create(persona=self.e.carla, terreno=self.e.t2, funcion='Jardinera')
        self.assertEqual(cliente(self.e.u_diego).delete(f'/api/puntos-acceso/{self.e.p3.pk}/').status_code, 204)
        self.assertFalse(AutorizacionAcceso.objects.exists())
        self.assertEqual(self.staff.delete(f'/api/personas/{self.e.carla.pk}/').status_code, 204)
        self.assertFalse(TrabajadorTerreno.objects.exists())

    def test_persona_con_credencial_responde_409(self):
        Credencial.objects.create(uid='RFID-9999', persona=self.e.carla)
        response = self.staff.delete(f'/api/personas/{self.e.carla.pk}/')
        self.assertEqual(response.status_code, 409)
        self.assertIn('credenciales', response.data['detail'])
        self.assertTrue(Persona.objects.filter(pk=self.e.carla.pk).exists())

    def test_terreno_con_trabajadores_responde_409(self):
        TrabajadorTerreno.objects.create(persona=self.e.carla, terreno=self.e.t2, funcion='Conserje')
        response = self.staff.delete(f'/api/terrenos/{self.e.t2.pk}/')
        self.assertEqual(response.status_code, 409)
        self.assertIn('trabajadores', response.data['detail'])
        self.assertTrue(Terreno.objects.filter(pk=self.e.t2.pk).exists())


class AutorizacionAccesoModeloTests(TestCase):
    def setUp(self):
        self.e = crear_escenario()
        self.ahora = timezone.now()

    def test_clean_rechaza_rango_invertido(self):
        autorizacion = AutorizacionAcceso(persona=self.e.sofia, punto_acceso=self.e.p1,
                                          valida_desde=self.ahora, valida_hasta=self.ahora - timedelta(days=1))
        with self.assertRaises(ValidationError):
            autorizacion.full_clean()
        autorizacion.valida_hasta = self.ahora
        autorizacion.full_clean()

    def test_vigencia(self):
        dia = timedelta(days=1)
        casos = [
            ({}, True),
            ({'valida_desde': self.ahora - dia, 'valida_hasta': self.ahora + dia}, True),
            ({'valida_desde': self.ahora}, True),
            ({'valida_hasta': self.ahora}, True),
            ({'valida_desde': self.ahora + dia}, False),
            ({'valida_hasta': self.ahora - dia}, False),
            ({'activa': False}, False),
        ]
        for datos, vigente in casos:
            self.assertEqual(AutorizacionAcceso(**datos).vigente_en(self.ahora), vigente, datos)


class IntentoAccesoAdminTests(TestCase):
    def test_admin_de_intentos_es_solo_lectura(self):
        e = crear_escenario()
        e.u_staff.is_superuser = True
        e.u_staff.save()
        intento = IntentoAcceso.objects.create(persona=e.sofia, punto_acceso=e.p1, resultado='DENEGADO',
                                               motivo='SIN_AUTORIZACION')
        self.client.force_login(e.u_staff)
        base = '/admin/accesos/intentoacceso/'
        self.assertEqual(self.client.get(base).status_code, 200)
        self.assertEqual(self.client.get(f'{base}add/').status_code, 403)
        self.assertEqual(self.client.get(f'{base}{intento.pk}/delete/').status_code, 403)
        # El detalle se puede ver, pero un POST no cambia nada.
        self.assertEqual(self.client.get(f'{base}{intento.pk}/change/').status_code, 200)
        self.client.post(f'{base}{intento.pk}/change/', {'resultado': 'PERMITIDO', 'motivo': 'AUTORIZADO'})
        intento.refresh_from_db()
        self.assertEqual((intento.resultado, intento.motivo), ('DENEGADO', 'SIN_AUTORIZACION'))


class DecidirAccesoTests(TestCase):
    """La regla pura, en el orden documentado en accesos/reglas.py."""

    def setUp(self):
        self.e = crear_escenario()
        self.ahora = timezone.now()

    def decidir(self, punto=None):
        return decidir_acceso(self.e.diego, punto or self.e.p1, self.ahora)

    def test_orden_de_las_reglas(self):
        self.assertEqual(self.decidir(), ('DENEGADO', 'SIN_AUTORIZACION'))
        autorizacion = AutorizacionAcceso.objects.create(persona=self.e.diego, punto_acceso=self.e.p1)
        self.assertEqual(self.decidir(), ('PERMITIDO', 'AUTORIZADO'))
        autorizacion.valida_hasta = self.ahora - timedelta(minutes=1)
        autorizacion.save()
        self.assertEqual(self.decidir(), ('DENEGADO', 'AUTORIZACION_FUERA_DE_VIGENCIA'))
        # Inactiva gana a fuera de vigencia.
        autorizacion.activa = False
        autorizacion.save()
        self.assertEqual(self.decidir(), ('DENEGADO', 'AUTORIZACION_INACTIVA'))
        # Punto inactivo gana a todo lo demás.
        self.e.p1.activo = False
        self.e.p1.save()
        self.assertEqual(self.decidir(), ('DENEGADO', 'ACCESO_INACTIVO'))

    def test_la_autorizacion_es_por_punto_y_no_guarda_nada(self):
        AutorizacionAcceso.objects.create(persona=self.e.diego, punto_acceso=self.e.p1)
        self.assertEqual(self.decidir(self.e.p2), ('DENEGADO', 'SIN_AUTORIZACION'))
        self.assertEqual(decidir_acceso(None, self.e.p1, self.ahora), ('DENEGADO', 'SIN_AUTORIZACION'))
        self.assertFalse(IntentoAcceso.objects.exists())
