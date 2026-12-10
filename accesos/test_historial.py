"""Historial: GET /api/intentos-acceso/ con alcance, filtros, orden y paginación."""
from datetime import datetime
from rest_framework.test import APIClient, APITestCase
from accesos.historial import ZONA_HISTORIAL
from accesos.models import IntentoAcceso
from config.pruebas import agregar_control_accesos, cliente, crear_escenario

URL = '/api/intentos-acceso/'


def hora(dia, horas, minutos=0):
    """Fecha y hora de noviembre de 2026 en Chile."""
    return datetime(2026, 11, dia, horas, minutos, tzinfo=ZONA_HISTORIAL)


class HistorialTests(APITestCase):
    def setUp(self):
        e = self.e = agregar_control_accesos(crear_escenario())

        def intento(persona, punto, fecha, resultado='PERMITIDO', motivo='AUTORIZADO'):
            return IntentoAcceso.objects.create(persona=persona, punto_acceso=punto, fecha_hora=fecha,
                                                resultado=resultado, motivo=motivo)

        # T1 y T2 los administra Ana; T3, Diego. P1, P2 (Casa 1), P4 y P5 son de T1; P3 de T3.
        self.i1 = intento(e.diego, e.p1, hora(1, 8))
        self.i2 = intento(e.diego, e.p4, hora(1, 9), 'DENEGADO', 'SIN_AUTORIZACION')
        self.i3 = intento(e.carla, e.p2, hora(2, 10))  # Carla vive en Casa 1, donde Diego es PROPIETARIO_ADMIN.
        self.i4 = intento(e.tomas, e.p1, hora(3, 7))
        self.i5 = intento(e.sofia, e.p3, hora(3, 12), 'DENEGADO', 'SIN_AUTORIZACION')
        # 22:30 del 4 en Chile ya es 5 de noviembre en UTC; 00:30 del 5 sigue siendo 5.
        self.i6 = intento(e.carla, e.p3, hora(4, 22, 30), 'DENEGADO', 'SIN_AUTORIZACION')
        self.i7 = intento(e.sofia, e.p3, hora(5, 0, 30), 'DENEGADO', 'SIN_AUTORIZACION')

    def ids(self, usuario, query=''):
        response = cliente(usuario).get(URL + query)
        self.assertEqual(response.status_code, 200, response.data)
        return [d['id'] for d in response.data['results']]

    def pks(self, *intentos):
        return [i.pk for i in intentos]

    # ------------------------------------------------------------ alcance

    def test_residente_ve_solo_sus_intentos(self):
        self.assertEqual(self.ids(self.e.u_sofia), self.pks(self.i7, self.i5))
        self.assertEqual(self.ids(self.e.u_tomas), self.pks(self.i4))
        # Filtrar por otra persona no amplía el alcance: lista vacía, no ajena.
        self.assertEqual(self.ids(self.e.u_sofia, f'?persona={self.e.diego.pk}'), [])
        self.assertEqual(self.ids(self.e.u_sofia, f'?terreno={self.e.t1.pk}'), [])

    def test_administradora_ve_los_de_sus_terrenos_y_no_otros(self):
        self.assertEqual(self.ids(self.e.u_ana), self.pks(self.i4, self.i3, self.i2, self.i1))
        self.assertEqual(self.ids(self.e.u_ana, f'?terreno={self.e.t3.pk}'), [])
        self.assertEqual(self.ids(self.e.u_ana, f'?persona={self.e.sofia.pk}'), [])

    def test_propietario_admin_no_ve_a_otros_residentes_de_su_terreno(self):
        # Diego: sus intentos (i1, i2) y los de T3, que administra (i5, i6, i7). No ve i3 (Carla en Casa 1)
        # ni i4 (Tomas en T1), aunque es PROPIETARIO_ADMIN de Casa 1.
        self.assertEqual(self.ids(self.e.u_diego), self.pks(self.i7, self.i6, self.i5, self.i2, self.i1))
        self.assertEqual(self.ids(self.e.u_diego, f'?persona={self.e.carla.pk}&terreno={self.e.t1.pk}'), [])

    def test_staff_ve_todo_y_sin_persona_ve_lista_vacia(self):
        self.assertEqual(len(self.ids(self.e.u_staff)), 7)
        response = cliente(self.e.u_sin_persona).get(URL)
        self.assertEqual(response.data, {'count': 0, 'next': None, 'previous': None, 'results': []})

    # ------------------------------------------------------------ filtros

    def test_cada_filtro_por_separado(self):
        e, staff = self.e, self.e.u_staff
        self.assertEqual(self.ids(staff, f'?persona={e.carla.pk}'), self.pks(self.i6, self.i3))
        self.assertEqual(self.ids(staff, f'?acceso={e.p1.pk}'), self.pks(self.i4, self.i1))
        self.assertEqual(self.ids(staff, f'?terreno={e.t3.pk}'), self.pks(self.i7, self.i6, self.i5))
        self.assertEqual(self.ids(staff, '?resultado=DeNeGaDo'), self.pks(self.i7, self.i6, self.i5, self.i2))
        self.assertEqual(self.ids(staff, '?resultado=permitido'), self.pks(self.i4, self.i3, self.i1))
        self.assertEqual(self.ids(staff, '?fecha_desde=2026-11-04'), self.pks(self.i7, self.i6))
        # fecha_hasta incluye el día completo en hora de Chile: i6 (22:30) entra, i7 (00:30 del 5) no.
        self.assertEqual(self.ids(staff, '?fecha_hasta=2026-11-04'),
                         self.pks(self.i6, self.i5, self.i4, self.i3, self.i2, self.i1))
        self.assertEqual(self.ids(staff, '?fecha_desde=2026-11-04&fecha_hasta=2026-11-04'), self.pks(self.i6))

    def test_filtros_combinados(self):
        e = self.e
        self.assertEqual(self.ids(e.u_ana, f'?persona={e.diego.pk}&resultado=permitido'), self.pks(self.i1))
        self.assertEqual(self.ids(e.u_ana, f'?acceso={e.p1.pk}&fecha_desde=2026-11-02'), self.pks(self.i4))
        self.assertEqual(
            self.ids(e.u_staff, f'?terreno={e.t3.pk}&resultado=denegado&fecha_desde=2026-11-03'
                                '&fecha_hasta=2026-11-04'),
            self.pks(self.i6, self.i5),
        )

    def test_valores_invalidos_responden_400(self):
        staff = cliente(self.e.u_staff)
        for query, campo in [
            ('?persona=abc', 'persona'), ('?acceso=-1', 'acceso'), ('?terreno=', 'terreno'),
            ('?resultado=talvez', 'resultado'), ('?fecha_desde=2026-13-01', 'fecha_desde'),
            ('?fecha_hasta=01-11-2026', 'fecha_hasta'), ('?fecha_desde=2026-11-31', 'fecha_desde'),
            ('?fecha_desde=2026-11-05&fecha_hasta=2026-11-04', 'fecha_desde'),
        ]:
            response = staff.get(URL + query)
            self.assertEqual(response.status_code, 400, query)
            self.assertIn(campo, response.data, query)

    # ------------------------------------------------------------ orden y paginación

    def test_orden_por_fecha_desc_con_desempate_por_id(self):
        empate = IntentoAcceso.objects.create(persona=self.e.diego, punto_acceso=self.e.p1, fecha_hora=hora(1, 8),
                                              resultado='PERMITIDO', motivo='AUTORIZADO')
        ids = self.ids(self.e.u_staff)
        self.assertEqual(ids[-2:], [empate.pk, self.i1.pk])
        esperado = sorted(IntentoAcceso.objects.all(), key=lambda i: (i.fecha_hora, i.pk), reverse=True)
        self.assertEqual(ids, [i.pk for i in esperado])

    def test_paginacion_de_10(self):
        for n in range(13):
            IntentoAcceso.objects.create(persona=self.e.tomas, punto_acceso=self.e.p1, fecha_hora=hora(10, 8, n),
                                         resultado='PERMITIDO', motivo='AUTORIZADO')
        ana = cliente(self.e.u_ana)
        pagina1 = ana.get(URL).data
        self.assertEqual((pagina1['count'], len(pagina1['results']), pagina1['previous']), (17, 10, None))
        self.assertIn('page=2', pagina1['next'])
        pagina2 = ana.get(URL + '?page=2').data
        self.assertEqual((pagina2['count'], len(pagina2['results']), pagina2['next']), (17, 7, None))
        self.assertIsNotNone(pagina2['previous'])
        vistos = [d['id'] for d in pagina1['results'] + pagina2['results']]
        self.assertEqual(len(set(vistos)), 17)
        self.assertEqual(vistos[-4:], self.pks(self.i4, self.i3, self.i2, self.i1))
        # Los filtros se mantienen en los enlaces de página.
        filtrado = ana.get(URL + f'?persona={self.e.tomas.pk}').data
        self.assertEqual(filtrado['count'], 14)
        self.assertIn(f'persona={self.e.tomas.pk}', filtrado['next'])

    # ------------------------------------------------------------ detalle y métodos

    def test_retrieve_dentro_y_fuera_del_alcance(self):
        e = self.e
        detalle = lambda usuario, intento: cliente(usuario).get(f'{URL}{intento.pk}/')
        self.assertEqual(detalle(e.u_diego, self.i1).data['motivo'], 'AUTORIZADO')
        self.assertEqual(detalle(e.u_diego, self.i5).status_code, 200)  # T3 lo administra Diego.
        self.assertEqual(detalle(e.u_ana, self.i3).status_code, 200)
        self.assertEqual(detalle(e.u_staff, self.i7).status_code, 200)
        for usuario, intento in [(e.u_diego, self.i3), (e.u_ana, self.i5), (e.u_sofia, self.i1),
                                 (e.u_sin_persona, self.i1)]:
            response = detalle(usuario, intento)
            self.assertEqual(response.status_code, 403, (usuario, intento))
            self.assertIn('alcance', response.data['detail'])

    def test_sin_token_responde_401(self):
        self.assertEqual(APIClient().get(URL).status_code, 401)
        self.assertEqual(APIClient().get(f'{URL}{self.i1.pk}/').status_code, 401)

    def test_no_se_edita_ni_elimina_405(self):
        for usuario in (self.e.u_diego, self.e.u_staff):
            c = cliente(usuario)
            url = f'{URL}{self.i1.pk}/'
            self.assertEqual(c.put(url, {'resultado': 'DENEGADO'}, format='json').status_code, 405)
            self.assertEqual(c.patch(url, {'resultado': 'DENEGADO'}, format='json').status_code, 405)
            self.assertEqual(c.delete(url).status_code, 405)
        self.i1.refresh_from_db()
        self.assertEqual((IntentoAcceso.objects.count(), self.i1.resultado), (7, 'PERMITIDO'))
