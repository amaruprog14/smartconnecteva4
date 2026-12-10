"""Filtros de GET /api/puntos-acceso/ sobre los datos de cargar_demo."""
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import override_settings
from rest_framework.test import APITestCase
from config.pruebas import cliente
from terrenos.models import Terreno
from viviendas.models import Vivienda

HASHER_RAPIDO = ['django.contrib.auth.hashers.MD5PasswordHasher']
URL = '/api/puntos-acceso/'


@override_settings(PASSWORD_HASHERS=HASHER_RAPIDO)
class FiltrosPuntosAccesoTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        call_command('cargar_demo', verbosity=0)
        cls.u = {u.username: u for u in get_user_model().objects.all()}
        cls.ter = {t.codigo: t.pk for t in Terreno.objects.all()}
        cls.casa1 = Vivienda.objects.get(terreno__codigo='TER-001', identificador='Casa 1').pk

    def nombres(self, usuario, query):
        response = cliente(self.u[usuario]).get(URL + query)
        self.assertEqual(response.status_code, 200, (query, response.data))
        return [p['nombre'] for p in response.data['results']]

    def test_cada_filtro(self):
        # TER-001: Porton principal, Puerta peatonal, Puerta Casa 1 y Porton de servicio (inactivo).
        # TER-003: Porton El Bosque. Orden predeterminado por nombre.
        t1 = self.ter['TER-001']
        self.assertEqual(self.nombres('staff', f'?terreno={self.ter["TER-003"]}'), ['Porton El Bosque'])
        self.assertEqual(self.nombres('staff', f'?vivienda={self.casa1}'), ['Puerta Casa 1'])
        self.assertEqual(self.nombres('ana', '?comun=false'), ['Puerta Casa 1'])
        self.assertEqual(self.nombres('ana', '?comun=true'),
                         ['Porton de servicio', 'Porton principal', 'Puerta peatonal'])
        self.assertEqual(self.nombres('ana', '?tipo=puerta'), ['Puerta Casa 1', 'Puerta peatonal'])
        self.assertEqual(self.nombres('ana', '?activo=false'), ['Porton de servicio'])
        self.assertEqual(self.nombres('ana', '?nombre=PORTON'), ['Porton de servicio', 'Porton principal'])
        self.assertEqual(len(self.nombres('ana', f'?terreno={t1}')), 4)

    def test_combinado(self):
        self.assertEqual(self.nombres('ana', f'?terreno={self.ter["TER-001"]}&activo=false'), ['Porton de servicio'])
        self.assertEqual(self.nombres('ana', '?comun=true&tipo=PORTON&activo=true'), ['Porton principal'])
        self.assertEqual(self.nombres('ana', f'?vivienda={self.casa1}&comun=true'), [])

    def test_no_amplia_el_alcance(self):
        self.assertEqual(self.nombres('sofia', f'?terreno={self.ter["TER-001"]}'), [])
        self.assertEqual(self.nombres('ana', f'?terreno={self.ter["TER-003"]}'), [])
        # Diego vive en Casa 1, pero solo ve los puntos del terreno que administra (TER-003).
        self.assertEqual(self.nombres('diego', f'?vivienda={self.casa1}'), [])
        self.assertEqual(self.nombres('diego', '?nombre=porton'), ['Porton El Bosque'])

    def test_valores_invalidos_responden_400(self):
        staff = cliente(self.u['staff'])
        for query, campo in [('?terreno=uno', 'terreno'), ('?vivienda=-3', 'vivienda'), ('?comun=quizas', 'comun'),
                             ('?tipo=VENTANA', 'tipo'), ('?activo=2', 'activo'), ('?nombre=', 'nombre')]:
            response = staff.get(URL + query)
            self.assertEqual(response.status_code, 400, query)
            self.assertIn(campo, response.data, query)
        # Varios errores a la vez: la respuesta nombra cada campo.
        response = staff.get(URL + '?tipo=VENTANA&activo=2')
        self.assertEqual((response.status_code, sorted(response.data)), (400, ['activo', 'tipo']))
