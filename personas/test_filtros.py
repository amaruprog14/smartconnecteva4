"""Filtros de GET /api/personas/ sobre los datos de cargar_demo."""
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import override_settings
from rest_framework.test import APITestCase
from config.pruebas import cliente

HASHER_RAPIDO = ['django.contrib.auth.hashers.MD5PasswordHasher']
URL = '/api/personas/'


@override_settings(PASSWORD_HASHERS=HASHER_RAPIDO)
class FiltrosPersonasTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        call_command('cargar_demo', verbosity=0)
        cls.u = {u.username: u for u in get_user_model().objects.all()}

    def codigos(self, usuario, query):
        response = cliente(self.u[usuario]).get(URL + query)
        self.assertEqual(response.status_code, 200, (query, response.data))
        return [p['codigo'] for p in response.data['results']]

    def test_cada_filtro(self):
        self.assertEqual(self.codigos('staff', '?codigo=PER-003'), ['PER-003'])
        self.assertEqual(self.codigos('staff', '?codigo=PER-0'), [])  # Exacto.
        self.assertEqual(self.codigos('staff', '?email=DIEGO@Example.com'), ['PER-002'])
        self.assertEqual(self.codigos('staff', '?nombre=ana'), ['PER-001'])  # En nombres.
        self.assertEqual(self.codigos('staff', '?nombre=FUENT'), ['PER-003'])  # En apellidos.
        # Orden predeterminado por apellidos: Muñoz, Reyes, Rojas, Soto y Vidal.
        self.assertEqual(self.codigos('staff', '?con_cuenta=true'),
                         ['PER-006', 'PER-007', 'PER-001', 'PER-002', 'PER-005'])
        self.assertEqual(self.codigos('staff', '?con_cuenta=FALSE'), ['PER-003', 'PER-004'])

    def test_combinado(self):
        self.assertEqual(self.codigos('staff', '?nombre=o&con_cuenta=false'), ['PER-004'])  # Pedro Lagos.
        self.assertEqual(self.codigos('staff', '?nombre=diego&email=diego@example.com&con_cuenta=true'), ['PER-002'])

    def test_no_amplia_el_alcance(self):
        self.assertEqual(self.codigos('diego', '?nombre=Ana'), [])
        self.assertEqual(self.codigos('diego', '?codigo=PER-001'), [])
        self.assertEqual(self.codigos('diego', '?nombre=diego'), ['PER-002'])

    def test_valores_invalidos_responden_400(self):
        staff = cliente(self.u['staff'])
        for query, campo in [('?con_cuenta=si', 'con_cuenta'), ('?nombre=', 'nombre'), ('?codigo=%20', 'codigo'),
                             ('?email=' + 'a' * 300, 'email')]:
            response = staff.get(URL + query)
            self.assertEqual(response.status_code, 400, query)
            self.assertIn(campo, response.data, query)
