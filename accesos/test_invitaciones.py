"""Invitaciones con QR: emisión, duración y auditoría, revocación, canje público, alcance y QR."""
from datetime import timedelta
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import override_settings
from django.utils import timezone
from rest_framework.test import APIClient, APITestCase
from accesos.invitaciones import imagen_qr
from accesos.models import AutorizacionAcceso, IntentoAcceso, Invitacion, RegistroDuracion
from config.pruebas import agregar_control_accesos, cliente, crear_escenario
from terrenos.models import OperadorTerreno
from viviendas.models import ParticipacionVivienda

INVITACIONES = '/api/invitaciones/'
CANJE = '/api/accesos/invitacion/'


class EscenarioInvitaciones(APITestCase):
    """T1 lo administra Ana. Diego es PROPIETARIO_ADMIN de Casa 1 (T1) y está autorizado en P1 y P2, no en P4.

    Carla (arrendataria de Casa 1) y Tomas (trabajador de T1) están autorizados en P1, pero no
    pueden invitar. Olga opera T1. Sofia no tiene vínculos.
    """

    def setUp(self):
        cache.clear()  # El throttle del canje guarda su historial en la caché.
        e = self.e = agregar_control_accesos(crear_escenario())
        User = get_user_model()
        e.u_carla = User.objects.create_user('carla')
        e.carla.usuario = e.u_carla
        e.carla.save()
        AutorizacionAcceso.objects.create(persona=e.carla, punto_acceso=e.p1)
        e.u_olga = User.objects.create_user('olga')
        e.olga = e.sofia.__class__.objects.create(codigo='P-OLGA', nombres='Olga', apellidos='Reyes',
                                                  email='olga@example.com', usuario=e.u_olga)
        OperadorTerreno.objects.create(persona=e.olga, terreno=e.t1)
        self.diego, self.ana = cliente(e.u_diego), cliente(e.u_ana)
        self.publico = APIClient()

    def invitar(self, usuario=None, punto=None, nombre='Juan Perez'):
        return cliente(usuario or self.e.u_diego).post(
            INVITACIONES, {'nombre_invitado': nombre, 'acceso': (punto or self.e.p1).pk}, format='json')

    def nueva(self, **kwargs):
        response = self.invitar(**kwargs)
        self.assertEqual(response.status_code, 201, response.data)
        return response.data

    def canjear(self, codigo, punto=None):
        return self.publico.post(CANJE, {'codigo_qr': codigo, 'acceso': (punto or self.e.p1).pk}, format='json')

    def assertCanje(self, response, resultado, motivo):
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual((response.data['resultado'], response.data['motivo']), (resultado, motivo))
        intento = IntentoAcceso.objects.get(pk=response.data['intento_id'])
        self.assertEqual((intento.medio, intento.persona, intento.resultado, intento.motivo),
                         ('qr', None, resultado, motivo))
        self.assertEqual(response.data['motivo_descripcion'], intento.get_motivo_display())
        return intento

    def vencer(self, invitacion_id, hace_minutos=45):
        """Simula que la invitación se emitió hace un rato, así ya venció."""
        invitacion = Invitacion.objects.get(pk=invitacion_id)
        invitacion.emitida_en = timezone.now() - timedelta(minutes=hace_minutos)
        invitacion.calcular_vencimiento()
        invitacion.save()
        return invitacion


class EmisionTests(EscenarioInvitaciones):
    def test_crear_con_30_minutos(self):
        antes = timezone.now()
        datos = self.nueva()
        invitacion = Invitacion.objects.get(pk=datos['id'])
        self.assertTrue(antes <= invitacion.emitida_en <= timezone.now())
        self.assertEqual(invitacion.vence_en, invitacion.emitida_en + timedelta(minutes=30))
        self.assertEqual((invitacion.solicitante, invitacion.punto_acceso, invitacion.estado, invitacion.duracion_minutos),
                         (self.e.diego, self.e.p1, 'VIGENTE', 30))
        self.assertEqual(
            {k: datos[k] for k in ('nombre_invitado', 'acceso', 'duracion_minutos', 'estado', 'codigo_qr')},
            {'nombre_invitado': 'Juan Perez', 'acceso': self.e.p1.pk, 'duracion_minutos': 30, 'estado': 'VIGENTE',
             'codigo_qr': invitacion.codigo},
        )
        self.assertGreaterEqual(len(invitacion.codigo), 43)
        self.assertEqual(datos['link_qr'], f'http://testserver/api/invitaciones/{invitacion.pk}/qr/')
        for campo in ('emitida_en', 'vence_en'):
            self.assertIn(campo, datos)

    def test_administrador_invita_aunque_no_este_autorizado(self):
        # Diego administra T3 y no tiene autorización en P3: igual puede invitar allí.
        self.assertEqual(self.invitar(punto=self.e.p3).status_code, 201)
        self.assertEqual(self.invitar(self.e.u_ana, self.e.p4).status_code, 201)

    def test_quienes_no_pueden_invitar_reciben_403(self):
        e = self.e
        casos = [(e.u_sofia, e.p1), (e.u_tomas, e.p1), (e.u_olga, e.p1), (e.u_carla, e.p1),
                 (e.u_staff, e.p1), (e.u_sin_persona, e.p1),
                 (e.u_diego, e.p4)]  # PROPIETARIO_ADMIN, pero sin autorización en la Puerta peatonal.
        for usuario, punto in casos:
            self.assertEqual(self.invitar(usuario, punto).status_code, 403, usuario.username)
        # Una participación PROPIETARIO (no admin) tampoco da derecho, ni una autorización vencida.
        ParticipacionVivienda.objects.filter(persona=e.carla).update(rol='PROPIETARIO')
        self.assertEqual(self.invitar(e.u_carla).status_code, 403)
        e.aut_diego_p1.valida_hasta = timezone.now() - timedelta(minutes=1)
        e.aut_diego_p1.save()
        self.assertEqual(self.invitar().status_code, 403)
        self.assertFalse(Invitacion.objects.exists())

    def test_campos_del_servidor_y_body_invalido_responden_400(self):
        for extra in ({'duracion_minutos': 600}, {'vence_en': '2030-01-01T00:00:00Z'}, {'codigo': 'X' * 43},
                      {'estado': 'VIGENTE'}, {'solicitante': self.e.ana.pk}):
            response = self.diego.post(INVITACIONES, {'nombre_invitado': 'Juan', 'acceso': self.e.p1.pk, **extra},
                                       format='json')
            self.assertEqual(response.status_code, 400, extra)
            self.assertIn('los calcula el servidor', response.data['detail'])
        for body in ({'nombre_invitado': 'Al', 'acceso': self.e.p1.pk}, {'acceso': self.e.p1.pk},
                     {'nombre_invitado': 'Juan', 'acceso': 'x'}, ['Juan']):
            self.assertEqual(self.diego.post(INVITACIONES, body, format='json').status_code, 400, body)
        self.assertEqual(self.diego.post(INVITACIONES, {'nombre_invitado': 'Juan', 'acceso': 999999},
                                         format='json').status_code, 404)
        self.assertEqual(APIClient().post(INVITACIONES, {'nombre_invitado': 'Juan', 'acceso': self.e.p1.pk},
                                          format='json').status_code, 401)
        self.assertFalse(Invitacion.objects.exists())


class DuracionTests(EscenarioInvitaciones):
    def test_cambio_del_predeterminado_solo_afecta_a_las_nuevas(self):
        anterior = self.nueva()
        response = self.ana.patch(f'/api/terrenos/{self.e.t1.pk}/duracion-invitaciones/', {'duracion_minutos': 45},
                                  format='json')
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data['duracion_invitacion_minutos'], 45)
        siguiente = self.nueva(nombre='Ana Maria')
        self.assertEqual(siguiente['duracion_minutos'], 45)
        nueva = Invitacion.objects.get(pk=siguiente['id'])
        self.assertEqual(nueva.vence_en, nueva.emitida_en + timedelta(minutes=45))
        vieja = Invitacion.objects.get(pk=anterior['id'])
        self.assertEqual((vieja.duracion_minutos, vieja.vence_en), (30, vieja.emitida_en + timedelta(minutes=30)))
        registro = RegistroDuracion.objects.get()
        self.assertEqual((registro.terreno, registro.invitacion, registro.usuario, registro.valor_anterior,
                          registro.valor_nuevo), (self.e.t1, None, self.e.u_ana, 30, 45))
        self.assertLess(abs(timezone.now() - registro.fecha), timedelta(seconds=10))
        self.assertEqual(response.data['registro']['id'], registro.pk)

    def test_predeterminado_solo_administrador_o_staff(self):
        url = f'/api/terrenos/{self.e.t1.pk}/duracion-invitaciones/'
        for usuario in (self.e.u_diego, self.e.u_olga, self.e.u_sofia):
            self.assertEqual(cliente(usuario).patch(url, {'duracion_minutos': 45}, format='json').status_code, 403)
        for valor in (0, -1, 1441, 'abc', None, True):
            self.assertEqual(self.ana.patch(url, {'duracion_minutos': valor}, format='json').status_code, 400, valor)
        self.assertEqual(self.ana.patch(url, {'duracion_minutos': 45, 'x': 1}, format='json').status_code, 400)
        self.assertFalse(RegistroDuracion.objects.exists())
        self.assertEqual(cliente(self.e.u_staff).patch(url, {'duracion_minutos': 1440}, format='json').status_code, 200)
        self.assertEqual(RegistroDuracion.objects.get().usuario, self.e.u_staff)
        # Repetir el mismo valor no deja un registro nuevo.
        self.assertIsNone(self.ana.patch(url, {'duracion_minutos': 1440}, format='json').data['registro'])
        self.assertEqual(RegistroDuracion.objects.count(), 1)

    def test_ajuste_de_una_vigente_conserva_codigo_y_emision(self):
        datos = self.nueva()
        invitacion = self.vencer(datos['id'], hace_minutos=45)  # Ya venció con 30 minutos.
        self.assertEqual(self.canjear(invitacion.codigo).data['motivo'], 'INVITACION_VENCIDA')
        # Vencida: no se ajusta (409). Se vuelve a vigente para probar el ajuste: emitida hace 20 minutos.
        self.assertEqual(self.ana.patch(f'{INVITACIONES}{invitacion.pk}/duracion/', {'duracion_minutos': 60},
                                        format='json').status_code, 409)
        invitacion = self.vencer(datos['id'], hace_minutos=20)
        emitida = invitacion.emitida_en
        response = self.ana.patch(f'{INVITACIONES}{invitacion.pk}/duracion/', {'duracion_minutos': 60}, format='json')
        self.assertEqual(response.status_code, 200, response.data)
        invitacion.refresh_from_db()
        self.assertEqual((invitacion.codigo, invitacion.emitida_en, invitacion.duracion_minutos, invitacion.vence_en),
                         (datos['codigo_qr'], emitida, 60, emitida + timedelta(minutes=60)))
        registro = RegistroDuracion.objects.get()
        self.assertEqual((registro.invitacion, registro.usuario, registro.valor_anterior, registro.valor_nuevo),
                         (invitacion, self.e.u_ana, 30, 60))
        # El canje usa el vencimiento nuevo: 40 minutos después de emitida, con 30 ya habría vencido.
        Invitacion.objects.filter(pk=invitacion.pk).update(emitida_en=emitida - timedelta(minutes=20),
                                                           vence_en=emitida + timedelta(minutes=40))
        self.assertCanje(self.canjear(invitacion.codigo), 'PERMITIDO', 'INVITACION_VIGENTE')

    def test_rechazos_del_ajuste(self):
        e = self.e
        vigente = self.nueva()
        url = f'{INVITACIONES}{vigente["id"]}/duracion/'
        # Solo el administrador del terreno: el solicitante, la operadora y el staff no.
        for usuario in (e.u_diego, e.u_olga, e.u_staff, e.u_sofia):
            self.assertEqual(cliente(usuario).patch(url, {'duracion_minutos': 60}, format='json').status_code, 403)
        for valor in (0, -5, 1441, 'sesenta', True):
            self.assertEqual(self.ana.patch(url, {'duracion_minutos': valor}, format='json').status_code, 400, valor)
        usada = self.nueva(nombre='Usada')
        self.canjear(usada['codigo_qr'])
        revocada = self.nueva(nombre='Revocada')
        self.diego.post(f'{INVITACIONES}{revocada["id"]}/revocar/')
        vencida = self.nueva(nombre='Vencida')
        self.vencer(vencida['id'])
        for datos, texto in ((usada, 'utilizada'), (revocada, 'revocada'), (vencida, 'venció')):
            response = self.ana.patch(f'{INVITACIONES}{datos["id"]}/duracion/', {'duracion_minutos': 60}, format='json')
            self.assertEqual(response.status_code, 409, datos['nombre_invitado'])
            self.assertIn(texto, response.data['detail'])
        self.assertFalse(RegistroDuracion.objects.exists())
        self.assertEqual(Invitacion.objects.get(pk=vigente['id']).duracion_minutos, 30)

    def test_registros_duracion_alcance_y_orden(self):
        url = f'/api/terrenos/{self.e.t1.pk}/duracion-invitaciones/'
        for valor in (45, 60, 90):
            self.ana.patch(url, {'duracion_minutos': valor}, format='json')
        cliente(self.e.u_diego).patch(f'/api/terrenos/{self.e.t3.pk}/duracion-invitaciones/', {'duracion_minutos': 20},
                                      format='json')
        ana = self.ana.get('/api/registros-duracion/').data
        self.assertEqual([r['valor_nuevo'] for r in ana['results']], [90, 60, 45])  # -fecha por defecto.
        asc = self.ana.get('/api/registros-duracion/?ordering=fecha&page_size=2').data
        self.assertEqual(([r['valor_nuevo'] for r in asc['results']], asc['count']), ([45, 60], 3))
        self.assertEqual([r['valor_nuevo'] for r in self.diego.get('/api/registros-duracion/').data['results']], [20])
        self.assertEqual(cliente(self.e.u_staff).get('/api/registros-duracion/').data['count'], 4)
        self.assertEqual(cliente(self.e.u_sofia).get('/api/registros-duracion/').data['count'], 0)
        self.assertEqual(self.ana.get('/api/registros-duracion/?ordering=valor_nuevo').status_code, 400)


class RevocarTests(EscenarioInvitaciones):
    def test_solicitante_y_administrador_revocan_una_vez(self):
        for revoca in (self.e.u_diego, self.e.u_ana):
            datos = self.nueva(nombre=f'Invitado de {revoca.username}')
            url = f'{INVITACIONES}{datos["id"]}/revocar/'
            response = cliente(revoca).post(url)
            self.assertEqual((response.status_code, response.data['estado']), (200, 'REVOCADA'))
            invitacion = Invitacion.objects.get(pk=datos['id'])
            self.assertEqual(invitacion.revocada_por, revoca)
            self.assertIsNotNone(invitacion.revocada_en)
            segunda = cliente(revoca).post(url)
            self.assertEqual(segunda.status_code, 409)
            self.assertIn('nunca se reactiva', segunda.data['detail'])

    def test_otros_no_revocan_y_no_se_revoca_lo_usado_o_vencido(self):
        datos = self.nueva()
        url = f'{INVITACIONES}{datos["id"]}/revocar/'
        for usuario in (self.e.u_sofia, self.e.u_tomas, self.e.u_olga, self.e.u_staff):
            self.assertEqual(cliente(usuario).post(url).status_code, 403, usuario.username)
        self.assertEqual(Invitacion.objects.get(pk=datos['id']).estado, 'VIGENTE')
        self.canjear(datos['codigo_qr'])
        self.assertEqual(self.diego.post(url).status_code, 409)
        vencida = self.nueva(nombre='Vencida')
        self.vencer(vencida['id'])
        self.assertEqual(self.diego.post(f'{INVITACIONES}{vencida["id"]}/revocar/').status_code, 409)
        self.assertEqual(Invitacion.objects.get(pk=vencida['id']).estado, 'VIGENTE')  # Nunca se toca.


class CanjeTests(EscenarioInvitaciones):
    def test_permitido_y_segundo_canje(self):
        datos = self.nueva()
        response = self.canjear(datos['codigo_qr'])
        intento = self.assertCanje(response, 'PERMITIDO', 'INVITACION_VIGENTE')
        self.assertEqual(response.data, {
            'intento_id': intento.pk, 'resultado': 'PERMITIDO', 'motivo': 'INVITACION_VIGENTE',
            'motivo_descripcion': 'Invitación vigente', 'persona': {'nombre': 'Juan Perez', 'tipo': 'invitado'},
            'acceso': {'id': self.e.p1.pk, 'nombre': self.e.p1.nombre}, 'invitacion_estado': 'UTILIZADA',
        })
        invitacion = Invitacion.objects.get(pk=datos['id'])
        self.assertEqual((invitacion.estado, invitacion.utilizada_en), ('UTILIZADA', intento.fecha_hora))
        self.assertEqual((intento.invitacion, intento.invitado_nombre, intento.solicitante),
                         (invitacion, 'Juan Perez', self.e.diego))
        segundo = self.canjear(datos['codigo_qr'])
        self.assertCanje(segundo, 'DENEGADO', 'INVITACION_UTILIZADA')
        self.assertEqual(set(segundo.data), {'intento_id', 'resultado', 'motivo', 'motivo_descripcion'})

    def test_vencida_y_revocada(self):
        vencida = self.nueva(nombre='Vencida')
        self.vencer(vencida['id'])
        self.assertCanje(self.canjear(vencida['codigo_qr']), 'DENEGADO', 'INVITACION_VENCIDA')
        revocada = self.nueva(nombre='Revocada')
        self.diego.post(f'{INVITACIONES}{revocada["id"]}/revocar/')
        self.assertCanje(self.canjear(revocada['codigo_qr']), 'DENEGADO', 'INVITACION_REVOCADA')
        self.assertEqual(Invitacion.objects.get(pk=vencida['id']).estado, 'VIGENTE')  # Vencida no se guarda.

    def test_puerta_distinta_no_consume(self):
        datos = self.nueva()
        response = self.canjear(datos['codigo_qr'], self.e.p4)
        intento = self.assertCanje(response, 'DENEGADO', 'ACCESO_INCORRECTO')
        self.assertEqual((intento.punto_acceso, intento.solicitante), (self.e.p4, self.e.diego))
        self.assertNotIn('persona', response.data)
        self.assertEqual(Invitacion.objects.get(pk=datos['id']).estado, 'VIGENTE')
        self.assertCanje(self.canjear(datos['codigo_qr']), 'PERMITIDO', 'INVITACION_VIGENTE')

    def test_codigo_desconocido_sin_persona(self):
        intento = self.assertCanje(self.canjear('codigo-que-no-existe'), 'DENEGADO', 'CODIGO_DESCONOCIDO')
        self.assertEqual((intento.invitacion, intento.solicitante, intento.invitado_nombre), (None, None, None))

    def test_punto_inactivo_no_consume(self):
        Invitacion.objects.all().delete()
        invitacion = Invitacion.objects.create(solicitante=self.e.diego, nombre_invitado='Juan', duracion_minutos=30,
                                               punto_acceso=self.e.p5)
        self.assertCanje(self.canjear(invitacion.codigo, self.e.p5), 'DENEGADO', 'ACCESO_INACTIVO')
        self.assertEqual(Invitacion.objects.get(pk=invitacion.pk).estado, 'VIGENTE')

    def test_body_invalido_400_y_acceso_inexistente_404(self):
        datos = self.nueva()
        for body in ({}, {'codigo_qr': datos['codigo_qr']}, {'acceso': self.e.p1.pk},
                     {'codigo_qr': '', 'acceso': self.e.p1.pk}, {'codigo_qr': datos['codigo_qr'], 'acceso': 'x'},
                     {'codigo_qr': datos['codigo_qr'], 'acceso': self.e.p1.pk, 'nombre': 'x'}, ['x']):
            self.assertEqual(self.publico.post(CANJE, body, format='json').status_code, 400, body)
        response = self.publico.post(CANJE, {'codigo_qr': datos['codigo_qr'], 'acceso': 999999}, format='json')
        self.assertEqual((response.status_code, response['Content-Type']), (404, 'application/json'))
        self.assertFalse(IntentoAcceso.objects.exists())
        self.assertEqual(Invitacion.objects.get(pk=datos['id']).estado, 'VIGENTE')

    def test_es_publico_aunque_venga_un_token(self):
        datos = self.nueva()
        token = APIClient(HTTP_AUTHORIZATION='Bearer token-invalido')
        response = token.post(CANJE, {'codigo_qr': datos['codigo_qr'], 'acceso': self.e.p1.pk}, format='json')
        self.assertEqual(response.data['resultado'], 'PERMITIDO')

    @override_settings(REST_FRAMEWORK={**settings.REST_FRAMEWORK, 'DEFAULT_THROTTLE_RATES': {'canje_qr': '3/min'}})
    def test_throttle_responde_429(self):
        codigos = [self.canjear('codigo-desconocido').status_code for _ in range(3)]
        self.assertEqual(codigos, [201, 201, 201])
        response = self.canjear('codigo-desconocido')
        self.assertEqual((response.status_code, response['Content-Type']), (429, 'application/json'))
        self.assertIn('detail', response.json())
        self.assertEqual(IntentoAcceso.objects.count(), 3)  # El rechazo no registra nada.

    def test_el_historial_nunca_guarda_el_codigo(self):
        datos = [self.nueva(nombre=f'Invitado {n}') for n in range(3)]
        self.canjear(datos[0]['codigo_qr'])
        self.canjear(datos[0]['codigo_qr'])
        self.canjear(datos[1]['codigo_qr'], self.e.p4)
        self.vencer(datos[2]['id'])
        self.canjear(datos[2]['codigo_qr'])
        self.assertEqual(IntentoAcceso.objects.count(), 4)
        for intento in IntentoAcceso.objects.values():
            for valor in intento.values():
                for d in datos:
                    self.assertNotIn(d['codigo_qr'], str(valor))
        # Tampoco en la respuesta del historial.
        texto = str(self.ana.get('/api/intentos-acceso/?page_size=100').data)
        self.assertFalse([d for d in datos if d['codigo_qr'] in texto])


class AlcanceInvitacionesTests(EscenarioInvitaciones):
    def test_listado_detalle_y_codigo_segun_quien_consulta(self):
        de_diego = self.nueva()
        de_ana = self.nueva(usuario=self.e.u_ana, nombre='Invitada de Ana')
        en_t3 = self.nueva(punto=self.e.p3, nombre='Invitado en T3')  # Diego administra T3.
        ids = lambda usuario: sorted(i['id'] for i in cliente(usuario).get(INVITACIONES).data['results'])
        self.assertEqual(ids(self.e.u_diego), sorted([de_diego['id'], en_t3['id']]))
        self.assertEqual(ids(self.e.u_ana), sorted([de_diego['id'], de_ana['id']]))  # Las de su terreno.
        self.assertEqual(ids(self.e.u_staff), sorted([de_diego['id'], de_ana['id'], en_t3['id']]))
        for usuario in (self.e.u_sofia, self.e.u_olga, self.e.u_tomas):
            self.assertEqual(ids(usuario), [])
        # codigo_qr: al solicitante y al administrador del terreno; al staff, null.
        self.assertEqual(self.ana.get(f'{INVITACIONES}{de_diego["id"]}/').data['codigo_qr'], de_diego['codigo_qr'])
        self.assertIsNone(cliente(self.e.u_staff).get(f'{INVITACIONES}{de_diego["id"]}/').data['codigo_qr'])
        self.assertTrue(all(i['codigo_qr'] is None for i in cliente(self.e.u_staff).get(INVITACIONES).data['results']))

    def test_diego_no_ve_ni_descarga_una_invitacion_ajena(self):
        de_ana = self.nueva(usuario=self.e.u_ana, nombre='Invitada de Ana')
        for url in (f'{INVITACIONES}{de_ana["id"]}/', f'{INVITACIONES}{de_ana["id"]}/qr/'):
            response = self.diego.get(url)
            self.assertEqual(response.status_code, 403, url)
            self.assertNotIn(de_ana['codigo_qr'], str(response.content))
        for usuario in (self.e.u_olga, self.e.u_sofia):
            self.assertEqual(cliente(usuario).get(f'{INVITACIONES}{de_ana["id"]}/').status_code, 403)
        self.assertEqual(cliente(self.e.u_staff).get(f'{INVITACIONES}{de_ana["id"]}/qr/').status_code, 403)
        self.assertEqual(self.diego.get(f'{INVITACIONES}999999/').status_code, 404)

    def test_qr_es_un_png_con_el_codigo(self):
        datos = self.nueva()
        for usuario in (self.e.u_diego, self.e.u_ana):
            response = cliente(usuario).get(f'{INVITACIONES}{datos["id"]}/qr/')
            self.assertEqual((response.status_code, response['Content-Type']), (200, 'image/png'))
            self.assertTrue(response.content.startswith(b'\x89PNG\r\n\x1a\n'))
            self.assertEqual(response.content, imagen_qr(Invitacion.objects.get(pk=datos['id'])))
        self.assertEqual(self.diego.get(f'{INVITACIONES}{datos["id"]}/qr/', HTTP_ACCEPT='image/png').status_code, 200)
        self.assertEqual(APIClient().get(f'{INVITACIONES}{datos["id"]}/qr/').status_code, 401)

    def test_filtros_orden_y_paginacion(self):
        creadas = [self.nueva(nombre=f'Invitado {n:02d}') for n in range(12)]
        self.canjear(creadas[0]['codigo_qr'])
        self.diego.post(f'{INVITACIONES}{creadas[1]["id"]}/revocar/')
        self.vencer(creadas[2]['id'])
        p1 = self.diego.get(INVITACIONES).data
        p2 = self.diego.get(INVITACIONES + '?page=2').data
        self.assertEqual((p1['count'], len(p1['results']), len(p2['results'])), (12, 10, 2))
        vistos = [i['id'] for i in p1['results'] + p2['results']]
        self.assertEqual(sorted(vistos), sorted(c['id'] for c in creadas))
        # Predeterminado -emitida_en con desempate -id.
        esperado = list(Invitacion.objects.order_by('-emitida_en', '-id').values_list('id', flat=True))
        self.assertEqual(vistos, esperado)
        asc = [i['id'] for i in self.diego.get(INVITACIONES + '?ordering=vence_en&page_size=100').data['results']]
        desc = [i['id'] for i in self.diego.get(INVITACIONES + '?ordering=-vence_en&page_size=100').data['results']]
        self.assertEqual(asc[0], creadas[2]['id'])  # La vencida vence primero.
        self.assertEqual(desc, list(Invitacion.objects.order_by('-vence_en', '-id').values_list('id', flat=True)))
        estado = lambda valor: [i['id'] for i in self.diego.get(f'{INVITACIONES}?estado={valor}').data['results']]
        self.assertEqual(estado('utilizada'), [creadas[0]['id']])
        self.assertEqual(estado('REVOCADA'), [creadas[1]['id']])
        self.assertEqual(estado('vencida'), [creadas[2]['id']])
        self.assertEqual(len(estado('vigente')), 9)
        self.assertEqual(self.diego.get(f'{INVITACIONES}?acceso={self.e.p3.pk}').data['count'], 0)
        for query in ('?estado=PERDIDA', '?acceso=x', '?ordering=nombre_invitado'):
            self.assertEqual(self.diego.get(INVITACIONES + query).status_code, 400, query)
        self.assertEqual(self.diego.get(INVITACIONES + '?page=9').status_code, 404)

    def test_historial_del_solicitante(self):
        datos = self.nueva()
        self.canjear(datos['codigo_qr'])
        intento = IntentoAcceso.objects.get()
        historial = lambda usuario: [i['id'] for i in cliente(usuario).get('/api/intentos-acceso/').data['results']]
        self.assertIn(intento.pk, historial(self.e.u_diego))   # Es su invitado.
        self.assertIn(intento.pk, historial(self.e.u_ana))     # Administra T1.
        self.assertIn(intento.pk, historial(self.e.u_olga))    # Opera T1.
        self.assertNotIn(intento.pk, historial(self.e.u_sofia))
        self.assertNotIn(intento.pk, historial(self.e.u_tomas))
        self.assertEqual(self.diego.get(f'/api/intentos-acceso/{intento.pk}/').data['invitado_nombre'], 'Juan Perez')
        self.assertEqual(cliente(self.e.u_tomas).get(f'/api/intentos-acceso/{intento.pk}/').status_code, 403)
