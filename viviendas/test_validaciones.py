"""Pruebas de longitud mínima del identificador de las viviendas."""
from rest_framework.test import APITestCase
from config.pruebas import cliente, crear_escenario


class LongitudViviendaTests(APITestCase):
    def setUp(self):
        self.escenario = crear_escenario()
        self.api = cliente(self.escenario.u_ana)

    def datos(self):
        return {
            'terreno': self.escenario.t1.pk,
            'identificador': 'Casa nueva',
            'tipo': 'CASA',
        }

    def test_post_rechaza_dos_caracteres(self):
        respuesta = self.api.post('/api/viviendas/', {**self.datos(), 'identificador': 'Ab'}, format='json')
        self.assertEqual(respuesta.status_code, 400)
        self.assertIn('identificador', respuesta.data)

    def test_post_acepta_tres_caracteres(self):
        respuesta = self.api.post('/api/viviendas/', {**self.datos(), 'identificador': 'Abc'}, format='json')
        self.assertEqual(respuesta.status_code, 201)

    def test_patch_rechaza_dos_caracteres_sin_modificar_la_vivienda(self):
        vivienda = self.escenario.v1
        respuesta = self.api.patch(
            f'/api/viviendas/{vivienda.pk}/', {'identificador': 'Ab'}, format='json',
        )
        self.assertEqual(respuesta.status_code, 400)
        self.assertIn('identificador', respuesta.data)
        vivienda.refresh_from_db()
        self.assertEqual(vivienda.identificador, 'Casa 1')

    def test_post_rechaza_solo_espacios(self):
        respuesta = self.api.post(
            '/api/viviendas/', {**self.datos(), 'identificador': '   '}, format='json',
        )
        self.assertEqual(respuesta.status_code, 400)
        self.assertIn('identificador', respuesta.data)
