"""Pruebas de longitud mínima del nombre de los terrenos."""
from rest_framework.test import APITestCase
from config.pruebas import cliente, crear_escenario


class LongitudTerrenoTests(APITestCase):
    def setUp(self):
        self.escenario = crear_escenario()
        self.api = cliente(self.escenario.u_staff)

    def datos(self):
        return {
            'codigo': 'T-NUEVO',
            'nombre': 'Nuevo',
            'direccion': 'Calle Nueva',
            'administrador': self.escenario.ana.pk,
        }

    def test_post_rechaza_dos_caracteres(self):
        respuesta = self.api.post('/api/terrenos/', {**self.datos(), 'nombre': 'Ab'}, format='json')
        self.assertEqual(respuesta.status_code, 400)
        self.assertIn('nombre', respuesta.data)

    def test_post_acepta_tres_caracteres(self):
        respuesta = self.api.post('/api/terrenos/', {**self.datos(), 'nombre': 'Abc'}, format='json')
        self.assertEqual(respuesta.status_code, 201)

    def test_patch_rechaza_dos_caracteres_sin_modificar_el_terreno(self):
        terreno = self.escenario.t1
        respuesta = self.api.patch(f'/api/terrenos/{terreno.pk}/', {'nombre': 'Ab'}, format='json')
        self.assertEqual(respuesta.status_code, 400)
        self.assertIn('nombre', respuesta.data)
        terreno.refresh_from_db()
        self.assertEqual(terreno.nombre, 'Terreno 1')

    def test_post_rechaza_solo_espacios(self):
        respuesta = self.api.post('/api/terrenos/', {**self.datos(), 'nombre': '   '}, format='json')
        self.assertEqual(respuesta.status_code, 400)
        self.assertIn('nombre', respuesta.data)
