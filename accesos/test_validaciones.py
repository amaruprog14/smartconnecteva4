"""Pruebas de longitud mínima del nombre de los puntos de acceso."""
from rest_framework.test import APITestCase
from config.pruebas import cliente, crear_escenario


class LongitudPuntoAccesoTests(APITestCase):
    def setUp(self):
        self.escenario = crear_escenario()
        self.api = cliente(self.escenario.u_ana)

    def datos(self):
        return {
            'terreno': self.escenario.t1.pk,
            'nombre': 'Porton nuevo',
            'tipo': 'PORTON',
        }

    def test_post_rechaza_dos_caracteres(self):
        respuesta = self.api.post('/api/puntos-acceso/', {**self.datos(), 'nombre': 'Ab'}, format='json')
        self.assertEqual(respuesta.status_code, 400)
        self.assertIn('nombre', respuesta.data)

    def test_post_acepta_tres_caracteres(self):
        respuesta = self.api.post('/api/puntos-acceso/', {**self.datos(), 'nombre': 'Abc'}, format='json')
        self.assertEqual(respuesta.status_code, 201)

    def test_patch_rechaza_dos_caracteres_sin_modificar_el_punto(self):
        punto = self.escenario.p1
        respuesta = self.api.patch(f'/api/puntos-acceso/{punto.pk}/', {'nombre': 'Ab'}, format='json')
        self.assertEqual(respuesta.status_code, 400)
        self.assertIn('nombre', respuesta.data)
        punto.refresh_from_db()
        self.assertEqual(punto.nombre, 'Porton')

    def test_post_rechaza_solo_espacios(self):
        respuesta = self.api.post('/api/puntos-acceso/', {**self.datos(), 'nombre': '   '}, format='json')
        self.assertEqual(respuesta.status_code, 400)
        self.assertIn('nombre', respuesta.data)
