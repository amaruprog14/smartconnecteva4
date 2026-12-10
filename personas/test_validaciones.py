"""Pruebas de longitud mínima en los nombres de las personas."""
from rest_framework.test import APITestCase
from config.pruebas import cliente, crear_escenario


class LongitudPersonaTests(APITestCase):
    def setUp(self):
        self.escenario = crear_escenario()
        self.api = cliente(self.escenario.u_staff)

    def datos(self):
        return {
            'codigo': 'P-NUEVA',
            'nombres': 'Nombre',
            'apellidos': 'Apellido',
            'email': 'nueva@example.com',
        }

    def test_post_rechaza_cada_campo_con_dos_caracteres(self):
        for campo in ('nombres', 'apellidos'):
            datos = self.datos()
            datos[campo] = 'Ab'
            respuesta = self.api.post('/api/personas/', datos, format='json')
            self.assertEqual(respuesta.status_code, 400)
            self.assertIn(campo, respuesta.data)

    def test_post_acepta_tres_caracteres_en_cada_campo(self):
        for campo in ('nombres', 'apellidos'):
            datos = self.datos()
            datos[campo] = 'Ana' if campo == 'nombres' else 'Roj'
            datos['codigo'] += campo
            datos['email'] = f'{campo}@example.com'
            respuesta = self.api.post('/api/personas/', datos, format='json')
            self.assertEqual(respuesta.status_code, 201)

    def test_patch_rechaza_cada_campo_corto_sin_modificar_la_persona(self):
        persona = self.escenario.ana
        url = f'/api/personas/{persona.pk}/'
        originales = {'nombres': persona.nombres, 'apellidos': persona.apellidos}

        for campo in originales:
            respuesta = self.api.patch(url, {campo: 'Ab'}, format='json')
            self.assertEqual(respuesta.status_code, 400)
            self.assertIn(campo, respuesta.data)
            persona.refresh_from_db()
            self.assertEqual(getattr(persona, campo), originales[campo])

    def test_post_rechaza_campos_con_solo_espacios(self):
        for campo in ('nombres', 'apellidos'):
            datos = self.datos()
            datos[campo] = '   '
            datos['codigo'] += campo
            datos['email'] = f'espacios-{campo}@example.com'
            respuesta = self.api.post('/api/personas/', datos, format='json')
            self.assertEqual(respuesta.status_code, 400)
            self.assertIn(campo, respuesta.data)
