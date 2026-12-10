"""Filtros de GET /api/terrenos/ sobre los datos de cargar_demo."""
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import override_settings
from rest_framework.test import APITestCase
from config.pruebas import cliente
from personas.models import Persona

HASHER_RAPIDO = ['django.contrib.auth.hashers.MD5PasswordHasher']
URL = '/api/terrenos/'


@override_settings(PASSWORD_HASHERS=HASHER_RAPIDO)
class FiltrosTerrenosTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        call_command('cargar_demo', verbosity=0)
        cls.u = {u.username: u for u in get_user_model().objects.all()}
        cls.ana = Persona.objects.get(codigo='PER-001')
        cls.diego = Persona.objects.get(codigo='PER-002')

    def codigos(self, usuario, query):
        response = cliente(self.u[usuario]).get(URL + query)
        self.assertEqual(response.status_code, 200, (query, response.data))
        return [t['codigo'] for t in response.data['results']]

    def test_cada_filtro(self):
        self.assertEqual(self.codigos('staff', '?codigo=TER-002'), ['TER-002'])
        self.assertEqual(self.codigos('staff', '?codigo=ter-002'), [])  # Exacto.
        self.assertEqual(self.codigos('staff', '?nombre=bosque'), ['TER-003'])
        # Orden predeterminado por nombre: El Bosque, Las Palmas y Los Aromos.
        self.assertEqual(self.codigos('staff', '?nombre=CONJUNTO'), ['TER-003', 'TER-002', 'TER-001'])
        self.assertEqual(self.codigos('staff', f'?administrador={self.ana.pk}'), ['TER-002', 'TER-001'])

    def test_combinado(self):
        self.assertEqual(self.codigos('staff', f'?administrador={self.ana.pk}&nombre=palmas'), ['TER-002'])
        self.assertEqual(self.codigos('staff', f'?administrador={self.diego.pk}&codigo=TER-001'), [])

    def test_no_amplia_el_alcance(self):
        # Diego administra TER-003 y vive en TER-001 y TER-002; Sofia no ve ninguno.
        self.assertEqual(self.codigos('diego', f'?administrador={self.ana.pk}'), ['TER-002', 'TER-001'])
        self.assertEqual(self.codigos('ana', '?codigo=TER-003'), [])
        self.assertEqual(self.codigos('sofia', '?nombre=conjunto'), [])

    def test_valores_invalidos_responden_400(self):
        staff = cliente(self.u['staff'])
        for query, campo in [('?administrador=ana', 'administrador'), ('?nombre=', 'nombre'),
                             ('?codigo=' + 'x' * 101, 'codigo')]:
            response = staff.get(URL + query)
            self.assertEqual(response.status_code, 400, query)
            self.assertIn(campo, response.data, query)
