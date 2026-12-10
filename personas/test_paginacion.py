"""Paginación obligatoria y ordenamiento (?ordering=) en todos los listados, sobre los datos de seed_demo."""
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.db.models import Q
from django.test import override_settings
from rest_framework.test import APIClient, APITestCase
from accesos.models import AutorizacionAcceso, Credencial, IntentoAcceso, PuntoAcceso
from config.pruebas import cliente
from personas.models import Persona
from terrenos.models import Terreno, TrabajadorTerreno
from viviendas.models import ParticipacionVivienda, Vivienda

HASHER_RAPIDO = ['django.contrib.auth.hashers.MD5PasswordHasher']
CLAVES_PAGINA = {'count', 'next', 'previous', 'results'}


@override_settings(PASSWORD_HASHERS=HASHER_RAPIDO)
class PaginacionOrdenamientoTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        call_command('seed_demo', verbosity=0)
        cls.u = {u.username: u for u in get_user_model().objects.all()}
        cls.casa1 = Vivienda.objects.get(terreno__codigo='TER-001', identificador='Casa 1')
        participaciones = f'/api/viviendas/{cls.casa1.pk}/participaciones/'
        # url: (campos ordenables con su campo de la BD, orden predeterminado, queryset completo del staff).
        cls.listados = {
            '/api/personas/': ({'apellidos': 'apellidos', 'nombres': 'nombres', 'codigo': 'codigo', 'id': 'id'},
                               'apellidos', Persona.objects.all()),
            '/api/terrenos/': ({'nombre': 'nombre', 'codigo': 'codigo', 'id': 'id'}, 'nombre', Terreno.objects.all()),
            '/api/viviendas/': ({'identificador': 'identificador', 'terreno': 'terreno_id', 'id': 'id'},
                                'identificador', Vivienda.objects.all()),
            participaciones: ({'rol': 'rol', 'persona': 'persona_id', 'id': 'id'}, 'id',
                              ParticipacionVivienda.objects.filter(vivienda=cls.casa1)),
            '/api/puntos-acceso/': ({'nombre': 'nombre', 'tipo': 'tipo', 'terreno': 'terreno_id', 'id': 'id'},
                                    'nombre', PuntoAcceso.objects.all()),
            '/api/intentos-acceso/': ({'fecha_hora': 'fecha_hora', 'resultado': 'resultado', 'medio': 'medio',
                                       'id': 'id'}, '-fecha_hora', IntentoAcceso.objects.all()),
            '/api/trabajadores-terreno/': ({'funcion': 'funcion', 'persona': 'persona_id', 'id': 'id'}, 'id',
                                           TrabajadorTerreno.objects.all()),
            '/api/autorizaciones-acceso/': ({'persona': 'persona_id', 'punto_acceso': 'punto_acceso_id', 'id': 'id'},
                                            'id', AutorizacionAcceso.objects.all()),
            '/api/credenciales/': ({'uid': 'uid', 'estado': 'estado', 'id': 'id'}, 'uid', Credencial.objects.all()),
        }

    def get(self, url, usuario='staff', codigo=200):
        response = cliente(self.u[usuario]).get(url)
        self.assertEqual(response.status_code, codigo, (url, getattr(response, 'data', None)))
        return response.data

    def recorrer(self, url, usuario='staff'):
        """Ids de todas las páginas, siguiendo los enlaces next."""
        vistos = []
        while url:
            pagina = self.get(url, usuario)
            vistos += [r['id'] for r in pagina['results']]
            url = pagina['next'].replace('http://testserver', '') if pagina['next'] else None
        return vistos

    def esperado(self, queryset, columna, descendente=False):
        """Ids en el orden documentado: el campo y, como desempate, id con el mismo signo."""
        signo = '-' if descendente else ''
        orden = [signo + columna] + ([signo + 'id'] if columna != 'id' else [])
        return list(queryset.order_by(*orden).values_list('id', flat=True))

    # ------------------------------------------------------------ paginación

    def test_todos_los_listados_vienen_paginados(self):
        for url, (_, _, queryset) in self.listados.items():
            pagina = self.get(url)
            self.assertEqual(set(pagina), CLAVES_PAGINA, url)
            self.assertEqual(pagina['count'], queryset.count(), url)
            self.assertEqual(len(pagina['results']), min(10, queryset.count()), url)
            self.assertIsNone(pagina['previous'], url)

    def test_detalle_info_y_operaciones_no_se_paginan(self):
        persona = Persona.objects.get(codigo='PER-002')
        self.assertEqual(self.get(f'/api/personas/{persona.pk}/?ordering=noexiste')['codigo'], 'PER-002')
        self.assertNotIn('results', APIClient().get('/api/info/').json())
        punto = PuntoAcceso.objects.get(terreno__codigo='TER-001', nombre='Porton principal')
        response = cliente(self.u['diego']).post('/api/intentos-acceso/', {'acceso': punto.pk}, format='json')
        self.assertEqual(response.status_code, 201)
        self.assertNotIn('results', response.data)

    def test_dos_paginas_sin_repetir_ni_saltar(self):
        p1, p2 = self.get('/api/personas/?page=1'), self.get('/api/personas/?page=2')
        ids1, ids2 = [p['id'] for p in p1['results']], [p['id'] for p in p2['results']]
        self.assertEqual((p1['count'], len(ids1), len(ids2)), (Persona.objects.count(), 10, 10))
        self.assertFalse(set(ids1) & set(ids2))
        # Las dos páginas son exactamente los 20 primeros del orden predeterminado: nada se salta.
        self.assertEqual(ids1 + ids2, self.esperado(Persona.objects.all(), 'apellidos')[:20])
        self.assertIn('page=2', p1['next'])
        self.assertIsNotNone(p2['previous'])
        # Recorriendo todas las páginas de cada listado se obtiene el listado completo, sin repetidos.
        for url, (campos, predeterminado, queryset) in self.listados.items():
            vistos = self.recorrer(url)
            columna = campos[predeterminado.lstrip('-')]
            self.assertEqual(vistos, self.esperado(queryset, columna, predeterminado.startswith('-')), url)
            self.assertEqual(len(vistos), len(set(vistos)), url)

    def test_page_size_y_su_maximo(self):
        pagina = self.get('/api/personas/?page_size=5&page=2')
        self.assertEqual(len(pagina['results']), 5)
        self.assertIn('page_size=5', pagina['next'])
        self.assertEqual([p['id'] for p in pagina['results']], self.esperado(Persona.objects.all(), 'apellidos')[5:10])
        self.assertEqual(len(self.get('/api/intentos-acceso/?page_size=1000')['results']), 100)  # Máximo 100.
        # Un page_size inválido usa el tamaño predeterminado (comportamiento estándar de DRF).
        for valor in ('0', '-3', 'abc', ''):
            self.assertEqual(len(self.get(f'/api/personas/?page_size={valor}')['results']), 10, valor)

    def test_pagina_inexistente_o_invalida_responde_404_json(self):
        for url in ('/api/personas/?page=999', '/api/personas/?page=0', '/api/terrenos/?page=abc',
                    '/api/intentos-acceso/?page=999'):
            response = cliente(self.u['staff']).get(url)
            self.assertEqual(response.status_code, 404, url)
            self.assertEqual(response['Content-Type'], 'application/json')
            self.assertEqual(response.json(), {'detail': 'Página inválida.'}, url)
        # Casa 1 tiene 3 participaciones: solo existe la página 1.
        participaciones = f'/api/viviendas/{self.casa1.pk}/participaciones/'
        self.assertEqual(self.get(participaciones + '?page=1', usuario='diego')['count'], 3)
        self.get(participaciones + '?page=2', usuario='diego', codigo=404)

    # ------------------------------------------------------------ ordenamiento

    def test_orden_predeterminado_de_cada_listado(self):
        for url, (campos, predeterminado, queryset) in self.listados.items():
            columna = campos[predeterminado.lstrip('-')]
            esperado = self.esperado(queryset, columna, predeterminado.startswith('-'))[:10]
            self.assertEqual([r['id'] for r in self.get(url)['results']], esperado, url)

    def test_ascendente_y_descendente_en_cada_campo(self):
        for url, (campos, _, queryset) in self.listados.items():
            for nombre, columna in campos.items():
                asc = [r['id'] for r in self.get(f'{url}?ordering={nombre}&page_size=100')['results']]
                desc = [r['id'] for r in self.get(f'{url}?ordering=-{nombre}&page_size=100')['results']]
                self.assertEqual(asc, self.esperado(queryset, columna)[:100], (url, nombre))
                self.assertEqual(desc, self.esperado(queryset, columna, descendente=True)[:100], (url, nombre))
        # Recorriendo todas las páginas, el orden descendente es exactamente el inverso del ascendente.
        asc = self.recorrer('/api/personas/?ordering=codigo&page_size=30')
        desc = self.recorrer('/api/personas/?ordering=-codigo&page_size=30')
        self.assertEqual(len(asc), Persona.objects.count())
        self.assertEqual(desc, asc[::-1])
        codigos = dict(Persona.objects.values_list('id', 'codigo'))
        self.assertEqual([codigos[i] for i in asc], sorted(codigos.values()))

    def test_desempate_estable_por_id(self):
        # Tres personas con los mismos apellidos: el desempate por id tiene el mismo signo que el campo.
        iguales = [Persona.objects.create(codigo=f'PER-EMP{n}', nombres='Empate', apellidos='Aaa Empate',
                                          email=f'empate{n}@example.com').pk for n in range(3)]
        primeros = lambda query: [p['id'] for p in self.get('/api/personas/' + query)['results']][:3]
        self.assertEqual(primeros('?ordering=apellidos'), iguales)
        ultimos = [p['id'] for p in self.get('/api/personas/?ordering=-apellidos&page_size=100&page=2')['results']]
        self.assertEqual(ultimos[-3:], iguales[::-1])
        # resultado tiene solo dos valores: a través de las páginas, (resultado, id) siempre avanza.
        for signo, avanza in (('', lambda a, b: a < b), ('-', lambda a, b: a > b)):
            ids = self.recorrer(f'/api/intentos-acceso/?ordering={signo}resultado&page_size=25')
            pares = [(i.resultado, i.pk) for i in sorted(IntentoAcceso.objects.filter(pk__in=ids),
                                                          key=lambda i: ids.index(i.pk))]
            self.assertEqual(len(ids), IntentoAcceso.objects.count())
            self.assertTrue(all(avanza(a, b) for a, b in zip(pares, pares[1:])), signo)

    def test_campo_de_orden_invalido_responde_400(self):
        staff = cliente(self.u['staff'])
        for url, (campos, _, _) in self.listados.items():
            for valor in ('noexiste', '-noexiste', '', 'nombre,codigo', '--id', 'ID', ' id'):
                response = staff.get(url, {'ordering': valor})
                self.assertEqual(response.status_code, 400, (url, valor))
                self.assertEqual(list(response.data), ['ordering'], (url, valor))
                mensaje = str(response.data['ordering'])
                self.assertTrue(mensaje.startswith('Campo no permitido. Usa: ' + ', '.join(campos)), mensaje)
        # email existe en el modelo, pero no es un campo ordenable de personas.
        self.assertEqual(staff.get('/api/personas/?ordering=email').status_code, 400)

    # ------------------------------------------------------------ alcance antes de filtrar, ordenar y paginar

    def test_alcance_con_filtros_orden_y_pagina(self):
        ana = Persona.objects.get(usuario__username='ana')
        # Historial de Ana: alcance + filtro + orden ascendente + páginas de 5.
        visibles = IntentoAcceso.objects.filter(Q(persona=ana) | Q(punto_acceso__terreno__administrador=ana),
                                                resultado='DENEGADO')
        url = '/api/intentos-acceso/?resultado=denegado&ordering=fecha_hora&page_size=5'
        self.assertEqual(self.get(url, 'ana')['count'], visibles.count())
        self.assertGreater(visibles.count(), 5)
        self.assertEqual(self.recorrer(url, 'ana'), self.esperado(visibles, 'fecha_hora'))
        # Los filtros, el orden y la página nunca amplían lo visible.
        pagina = self.get('/api/personas/?nombre=o&ordering=-codigo&page=1', 'diego')
        self.assertEqual((pagina['count'], [p['codigo'] for p in pagina['results']]), (1, ['PER-002']))
        self.get('/api/personas/?ordering=codigo&page=2', 'diego', codigo=404)
        self.assertEqual([p['nombre'] for p in self.get('/api/puntos-acceso/?nombre=porton&ordering=-nombre',
                                                         'diego')['results']], ['Porton El Bosque'])
        self.assertEqual(self.get('/api/puntos-acceso/?ordering=-terreno&page_size=100', 'sofia')['count'], 0)
        self.assertEqual([c['uid'] for c in self.get('/api/credenciales/?ordering=-uid', 'ana')['results']],
                         ['RFID-0001'])
        terrenos_ana = self.get('/api/terrenos/?ordering=-codigo', 'ana')['results']
        self.assertEqual([t['codigo'] for t in terrenos_ana], ['TER-002', 'TER-001'])

    def test_participaciones_ordenadas_respetando_el_alcance(self):
        url = f'/api/viviendas/{self.casa1.pk}/participaciones/'
        roles = lambda query: [p['rol'] for p in self.get(url + query, 'diego')['results']]
        self.assertEqual(roles('?ordering=rol'), ['ARRENDATARIO', 'CONVIVIENTE', 'PROPIETARIO_ADMIN'])
        self.assertEqual(roles('?ordering=-rol'), ['PROPIETARIO_ADMIN', 'CONVIVIENTE', 'ARRENDATARIO'])
        self.assertEqual(roles('?activa=true&ordering=-rol&page_size=1&page=3'), ['ARRENDATARIO'])
        self.get(url + '?ordering=vivienda', 'diego', codigo=400)
        # El alcance va primero: quien no participa recibe 403, aunque el orden también sea inválido.
        self.get(url + '?ordering=vivienda', 'ana', codigo=403)
