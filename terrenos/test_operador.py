"""Operador de terreno: consulta personas, terreno, viviendas, puntos e historial de su terreno, sin modificar."""
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.db import IntegrityError
from django.test import TestCase, override_settings
from rest_framework.test import APITestCase
from accesos.models import AutorizacionAcceso, Credencial, IntentoAcceso, PuntoAcceso
from config.pruebas import agregar_control_accesos, cliente, crear_escenario, ids
from personas.management.commands.cargar_demo import CLAVE_DEMO
from personas.models import Persona
from terrenos.models import OperadorTerreno, Terreno
from viviendas.models import ParticipacionVivienda, Vivienda

HASHER_RAPIDO = ['django.contrib.auth.hashers.MD5PasswordHasher']


def conteos():
    return [modelo.objects.count() for modelo in (Persona, Terreno, Vivienda, ParticipacionVivienda, PuntoAcceso,
                                                   AutorizacionAcceso, IntentoAcceso)]


class OperadorTerrenoTests(APITestCase):
    def setUp(self):
        # T1 (de Ana): Casa 1 con Diego y Carla, Tomas como trabajador y los puntos P1, P2, P4 y P5.
        # T3 (de Diego): Depto 101 y P3. Sofia no está vinculada a T1.
        e = self.e = agregar_control_accesos(crear_escenario())
        e.u_olga = get_user_model().objects.create_user('olga')
        e.olga = Persona.objects.create(codigo='P-OLGA', nombres='Olga', apellidos='Reyes', email='olga@example.com',
                                        usuario=e.u_olga)
        e.operacion = OperadorTerreno.objects.create(persona=e.olga, terreno=e.t1)
        self.olga = cliente(e.u_olga)
        nuevo = lambda persona, punto: IntentoAcceso.objects.create(persona=persona, punto_acceso=punto,
                                                                    resultado='DENEGADO', motivo='SIN_AUTORIZACION')
        self.i_t1 = [nuevo(e.diego, e.p1), nuevo(e.tomas, e.p4), nuevo(None, e.p1)]
        self.i_t3 = nuevo(e.sofia, e.p3)

    def ver(self, url):
        response = self.olga.get(url)
        self.assertEqual(response.status_code, 200, (url, response.data))
        return response

    # ------------------------------------------------------------ consulta

    def test_ve_las_personas_vinculadas_a_su_terreno(self):
        e = self.e
        # Ella misma, la administradora, los residentes de Casa 1 y el trabajador. No Sofia.
        self.assertEqual(ids(self.ver('/api/personas/')),
                         sorted([e.olga.pk, e.ana.pk, e.diego.pk, e.carla.pk, e.tomas.pk]))
        self.assertEqual(self.ver(f'/api/personas/{e.carla.pk}/').data['codigo'], 'P-CARLA')
        self.assertEqual(self.olga.get(f'/api/personas/{e.sofia.pk}/').status_code, 403)
        # Una participación inactiva ya no vincula.
        ParticipacionVivienda.objects.filter(persona=e.carla).update(activa=False)
        self.assertNotIn(e.carla.pk, ids(self.ver('/api/personas/')))
        self.assertEqual(self.olga.get(f'/api/personas/{e.carla.pk}/').status_code, 403)

    def test_ve_su_terreno_sus_viviendas_y_sus_puntos(self):
        e = self.e
        self.assertEqual(ids(self.ver('/api/terrenos/')), [e.t1.pk])
        self.assertEqual(ids(self.ver('/api/viviendas/')), [e.v1.pk])
        self.assertEqual(ids(self.ver('/api/puntos-acceso/')), sorted([e.p1.pk, e.p2.pk, e.p4.pk, e.p5.pk]))
        for url in (f'/api/terrenos/{e.t1.pk}/', f'/api/viviendas/{e.v1.pk}/', f'/api/puntos-acceso/{e.p2.pk}/'):
            self.ver(url)
        for url in (f'/api/terrenos/{e.t2.pk}/', f'/api/terrenos/{e.t3.pk}/', f'/api/viviendas/{e.v3.pk}/',
                    f'/api/puntos-acceso/{e.p3.pk}/'):
            self.assertEqual(self.olga.get(url).status_code, 403, url)

    def test_ve_el_historial_de_su_terreno(self):
        ver = self.ver('/api/intentos-acceso/')
        self.assertEqual(sorted(i['id'] for i in ver.data['results']), sorted(i.pk for i in self.i_t1))
        self.ver(f'/api/intentos-acceso/{self.i_t1[2].pk}/')  # También el de un uid sin persona.
        self.assertEqual(self.olga.get(f'/api/intentos-acceso/{self.i_t3.pk}/').status_code, 403)

    def test_filtros_orden_y_pagina_no_amplian_el_alcance(self):
        e = self.e
        self.assertEqual(self.ver(f'/api/terrenos/?codigo=T3').data['count'], 0)
        self.assertEqual(self.ver(f'/api/intentos-acceso/?terreno={e.t3.pk}&ordering=-id').data['count'], 0)
        self.assertEqual(self.ver(f'/api/personas/?nombre=sofia').data['count'], 0)
        pagina = self.ver('/api/puntos-acceso/?ordering=-nombre&page_size=2&page=2').data
        self.assertEqual((pagina['count'], [p['nombre'] for p in pagina['results']]),
                         (4, ['Porton de servicio', 'Porton']))

    def test_no_amplia_otras_consultas(self):
        e = self.e
        # Trabajadores, autorizaciones y credenciales siguen siendo los propios (no tiene).
        for url in ('/api/trabajadores-terreno/', '/api/autorizaciones-acceso/', '/api/credenciales/'):
            self.assertEqual(self.ver(url).data['count'], 0, url)
        # Ver las participaciones de una vivienda exige participar en ella.
        self.assertEqual(self.olga.get(f'/api/viviendas/{e.v1.pk}/participaciones/').status_code, 403)

    # ------------------------------------------------------------ sin escritura

    def test_no_crea_edita_ni_borra_403(self):
        e, olga = self.e, self.olga
        antes = conteos()
        rechazos = [
            olga.post('/api/personas/', {'codigo': 'X', 'nombres': 'Nueva', 'apellidos': 'Persona',
                                         'email': 'x@example.com'}, format='json'),
            olga.patch(f'/api/personas/{e.carla.pk}/', {'nombres': 'Cambio'}, format='json'),
            olga.delete(f'/api/personas/{e.carla.pk}/'),
            olga.patch(f'/api/terrenos/{e.t1.pk}/', {'nombre': 'Cambio'}, format='json'),
            olga.put(f'/api/terrenos/{e.t1.pk}/', {'codigo': 'T1', 'nombre': 'Cambio', 'direccion': 'X',
                                                   'administrador': e.ana.pk}, format='json'),
            olga.delete(f'/api/terrenos/{e.t1.pk}/'),
            olga.post('/api/viviendas/', {'terreno': e.t1.pk, 'identificador': 'Casa 9', 'tipo': 'CASA'}, format='json'),
            olga.patch(f'/api/viviendas/{e.v1.pk}/', {'tipo': 'DEPARTAMENTO'}, format='json'),
            olga.delete(f'/api/viviendas/{e.v1.pk}/'),
            olga.post('/api/puntos-acceso/', {'terreno': e.t1.pk, 'nombre': 'Porton nuevo', 'tipo': 'PORTON'},
                      format='json'),
            olga.patch(f'/api/puntos-acceso/{e.p1.pk}/', {'activo': False}, format='json'),
            olga.delete(f'/api/puntos-acceso/{e.p4.pk}/'),
            olga.post(f'/api/viviendas/{e.v1.pk}/participaciones/', {'persona': e.sofia.pk, 'rol': 'CONVIVIENTE'},
                      format='json'),
        ]
        for response in rechazos:
            self.assertEqual(response.status_code, 403, (response.request['PATH_INFO'], response.data))
        self.assertEqual(conteos(), antes)
        e.t1.refresh_from_db()
        e.p1.refresh_from_db()
        self.assertEqual((e.t1.nombre, e.p1.activo), ('Terreno 1', True))
        # Los mensajes del detalle explican que solo puede consultar.
        self.assertIn('operador', rechazos[3].data['detail'])
        self.assertIn('operador', rechazos[10].data['detail'])

    def test_puede_editar_su_propia_persona_como_cualquier_cuenta(self):
        response = self.olga.patch(f'/api/personas/{self.e.olga.pk}/', {'nombres': 'Olga Maria'}, format='json')
        self.assertEqual(response.status_code, 200)

    def test_operador_inactivo_vuelve_al_alcance_normal(self):
        self.e.operacion.activo = False
        self.e.operacion.save()
        self.assertEqual(ids(self.ver('/api/personas/')), [self.e.olga.pk])
        for url in ('/api/terrenos/', '/api/viviendas/', '/api/puntos-acceso/', '/api/intentos-acceso/'):
            self.assertEqual(self.ver(url).data['count'], 0, url)
        self.assertEqual(self.olga.get(f'/api/terrenos/{self.e.t1.pk}/').status_code, 403)

    def test_administrar_otro_terreno_no_le_permite_escribir_en_el_que_opera(self):
        # Olga administra T2: puede crear allí, pero en T1 (que opera) sigue siendo 403.
        Terreno.objects.filter(pk=self.e.t2.pk).update(administrador=self.e.olga)
        self.assertEqual(self.olga.post('/api/puntos-acceso/', {'terreno': self.e.t2.pk, 'nombre': 'Porton T2',
                                                                'tipo': 'PORTON'}, format='json').status_code, 201)
        self.assertEqual(self.olga.post('/api/puntos-acceso/', {'terreno': self.e.t1.pk, 'nombre': 'Porton T1',
                                                                'tipo': 'PORTON'}, format='json').status_code, 403)


class OperadorTerrenoModeloTests(TestCase):
    def test_uno_por_persona_y_terreno_y_protect(self):
        e = crear_escenario()
        OperadorTerreno.objects.create(persona=e.sofia, terreno=e.t2)
        with self.assertRaises(IntegrityError):
            OperadorTerreno.objects.create(persona=e.sofia, terreno=e.t2)

    def test_terreno_con_operadores_responde_409(self):
        e = crear_escenario()
        OperadorTerreno.objects.create(persona=e.sofia, terreno=e.t2)
        response = cliente(e.u_staff).delete(f'/api/terrenos/{e.t2.pk}/')
        self.assertEqual(response.status_code, 409)
        self.assertIn('operadores', response.data['detail'])


@override_settings(PASSWORD_HASHERS=HASHER_RAPIDO)
class OlgaDemoTests(TestCase):
    def test_olga_es_operadora_de_ter_001(self):
        call_command('cargar_demo', verbosity=0)
        call_command('cargar_demo', verbosity=0)
        olga = get_user_model().objects.get(username='olga')
        self.assertTrue(olga.check_password(CLAVE_DEMO))
        self.assertFalse(olga.is_staff)
        self.assertEqual(list(OperadorTerreno.objects.values_list('persona__codigo', 'terreno__codigo', 'activo')),
                         [('PER-007', 'TER-001', True)])
        self.assertFalse(Credencial.objects.filter(persona=olga.persona).exists())
        response = self.client.post('/api/token/', {'username': 'olga', 'password': CLAVE_DEMO},
                                    content_type='application/json')
        self.assertEqual(response.status_code, 200)
