"""Filtros de GET /api/viviendas/{id}/participaciones/ sobre los datos de cargar_demo."""
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import override_settings
from rest_framework.test import APITestCase
from config.pruebas import cliente
from personas.models import Persona
from viviendas.models import ParticipacionVivienda, Vivienda

HASHER_RAPIDO = ['django.contrib.auth.hashers.MD5PasswordHasher']


@override_settings(PASSWORD_HASHERS=HASHER_RAPIDO)
class FiltrosParticipacionesTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        call_command('cargar_demo', verbosity=0)
        cls.u = {u.username: u for u in get_user_model().objects.all()}
        cls.casa1 = Vivienda.objects.get(terreno__codigo='TER-001', identificador='Casa 1')
        cls.url = f'/api/viviendas/{cls.casa1.pk}/participaciones/'
        cls.carla = Persona.objects.get(codigo='PER-003')

    def nombres(self, usuario, query):
        response = cliente(self.u[usuario]).get(self.url + query)
        self.assertEqual(response.status_code, 200, (query, response.data))
        return [p['persona_nombre'] for p in response.data['results']]

    def test_cada_filtro(self):
        # Casa 1: Diego PROPIETARIO_ADMIN, Carla ARRENDATARIO y Pedro CONVIVIENTE.
        self.assertEqual(self.nombres('diego', '?rol=propietario_admin'), ['Diego Soto'])
        self.assertEqual(self.nombres('diego', '?rol=CONVIVIENTE'), ['Pedro Lagos'])
        self.assertEqual(self.nombres('diego', f'?persona={self.carla.pk}'), ['Carla Fuentes'])
        self.assertEqual(self.nombres('diego', '?activa=false'), [])
        ParticipacionVivienda.objects.filter(vivienda=self.casa1, rol='CONVIVIENTE').update(activa=False)
        self.assertEqual(self.nombres('diego', '?activa=false'), ['Pedro Lagos'])
        self.assertEqual(self.nombres('diego', '?activa=true'), ['Diego Soto', 'Carla Fuentes'])

    def test_combinado(self):
        self.assertEqual(self.nombres('diego', '?rol=arrendatario&activa=true'), ['Carla Fuentes'])
        self.assertEqual(self.nombres('staff', f'?rol=propietario_admin&persona={self.carla.pk}'), [])

    def test_no_amplia_el_alcance(self):
        # Ana administra TER-001 pero no participa en Casa 1: sigue recibiendo 403 con cualquier filtro.
        for usuario in ('ana', 'sofia'):
            self.assertEqual(cliente(self.u[usuario]).get(self.url + '?rol=propietario_admin').status_code, 403)
            self.assertEqual(cliente(self.u[usuario]).get(self.url + '?rol=VECINO').status_code, 403)

    def test_valores_invalidos_responden_400(self):
        diego = cliente(self.u['diego'])
        for query, campo in [('?rol=VECINO', 'rol'), ('?activa=1', 'activa'), ('?persona=carla', 'persona')]:
            response = diego.get(self.url + query)
            self.assertEqual(response.status_code, 400, query)
            self.assertIn(campo, response.data, query)
        # El POST de la operación no cambia: los query params no lo afectan.
        antes = ParticipacionVivienda.objects.count()
        response = diego.post(self.url + '?rol=VECINO', {'persona': self.carla.pk, 'rol': 'CONVIVIENTE'},
                              format='json')
        self.assertEqual((response.status_code, list(response.data)), (400, ['persona']))  # Duplicado, como siempre.
        self.assertEqual(ParticipacionVivienda.objects.count(), antes)
