"""Comando seed_demo: volumen, idempotencia, relaciones válidas y coherencia con las reglas."""
from django.core.management import call_command
from django.db.models import F
from django.test import TestCase, override_settings
from accesos.models import AutorizacionAcceso, Credencial, IntentoAcceso, Invitacion, PuntoAcceso
from accesos.reglas import decidir_acceso
from personas.management.commands.seed_demo import ZONA, conteos
from personas.models import Persona
from terrenos.models import Terreno, TrabajadorTerreno
from viviendas.models import ParticipacionVivienda, Vivienda

HASHER_RAPIDO = ['django.contrib.auth.hashers.MD5PasswordHasher']


@override_settings(PASSWORD_HASHERS=HASHER_RAPIDO)
class SeedDemoTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command('seed_demo', verbosity=0)
        cls.primera = conteos()

    def test_unos_100_registros_por_tabla_maestra(self):
        for modelo in ('Personas', 'Terrenos', 'Viviendas', 'Puntos de acceso'):
            self.assertTrue(90 <= self.primera[modelo] <= 130, (modelo, self.primera[modelo]))
        self.assertTrue(25 <= self.primera['Trabajadores'] <= 35, self.primera)
        self.assertTrue(150 <= self.primera['Autorizaciones'] <= 260, self.primera)
        self.assertTrue(250 <= self.primera['Intentos'] <= 350, self.primera)
        self.assertTrue(90 <= self.primera['Credenciales'] <= 110, self.primera)

    def test_credenciales_casi_una_por_persona(self):
        # Una por persona, salvo Diego: RFID-0002 activa y RFID-9002 (su tarjeta anterior) bloqueada.
        self.assertEqual(Credencial.objects.values('persona').distinct().count(), Credencial.objects.count() - 1)
        self.assertEqual(sorted(Credencial.objects.filter(persona__usuario__username='diego')
                                .values_list('uid', 'estado')), [('RFID-0002', 'ACTIVA'), ('RFID-9002', 'BLOQUEADA')])
        self.assertGreaterEqual(Credencial.objects.count(), Persona.objects.count() - 10)
        estados = set(Credencial.objects.values_list('estado', flat=True))
        self.assertEqual(estados, set(Credencial.Estado.values))
        self.assertEqual(Credencial.objects.exclude(estado='ACTIVA').count(), 10)
        self.assertEqual(Credencial.objects.filter(estado='BLOQUEADA').count(), 6)
        self.assertTrue(all(uid.startswith('RFID-') for uid in Credencial.objects.values_list('uid', flat=True)))
        # Las de la demo son estables: RFID-0002 es de Diego.
        self.assertEqual(Credencial.objects.get(uid='RFID-0002').persona.usuario.username, 'diego')

    def test_los_numeros_de_la_demo_no_cambian(self):
        # El guion de la demo depende de estos valores tras flush + seed_demo.
        ana = Persona.objects.get(usuario__username='ana')
        diego = Persona.objects.get(usuario__username='diego')
        movil = IntentoAcceso.objects.exclude(medio='qr')
        self.assertEqual(movil.count(), 300)
        self.assertEqual(IntentoAcceso.objects.filter(punto_acceso__terreno__administrador=ana).count(), 46)
        self.assertEqual(diego.intentos.count(), 31)
        # Los intentos base son por móvil, con proximidad simulada y sin credencial ni datos del lector.
        self.assertFalse(movil.exclude(medio='movil').exists())
        self.assertFalse(movil.exclude(contexto_proximidad='simulada').exists())
        self.assertFalse(IntentoAcceso.objects.filter(credencial__isnull=False).exists())
        self.assertFalse(IntentoAcceso.objects.filter(uid_recibido__isnull=False).exists())
        # Los 9 intentos qr están en terrenos de la carga masiva: no cambian los números de TER-001 a TER-003.
        qr = IntentoAcceso.objects.filter(medio='qr')
        self.assertEqual(qr.count(), 9)
        self.assertFalse(qr.exclude(punto_acceso__terreno__codigo__startswith='TER-S').exists())
        self.assertFalse(qr.filter(persona__isnull=False).exists())

    def test_segunda_ejecucion_no_cambia_nada(self):
        huella = lambda: sorted(IntentoAcceso.objects.values_list(
            'persona__codigo', 'punto_acceso__nombre', 'fecha_hora', 'resultado', 'motivo'), key=str)
        antes = huella()
        call_command('seed_demo', verbosity=0)
        self.assertEqual(conteos(), self.primera)
        self.assertEqual(huella(), antes)

    def test_relaciones_validas(self):
        # Puntos de vivienda en el terreno de su vivienda; cada terreno con un acceso común.
        self.assertFalse(PuntoAcceso.objects.filter(vivienda__isnull=False)
                         .exclude(vivienda__terreno=F('terreno')).exists())
        for terreno in Terreno.objects.filter(codigo__startswith='TER-S'):
            self.assertTrue(terreno.puntos_acceso.filter(vivienda__isnull=True, activo=True).exists(), terreno)
        # Cada vivienda sembrada con exactamente un PROPIETARIO_ADMIN activo.
        for vivienda in Vivienda.objects.filter(terreno__codigo__startswith='TER-S'):
            self.assertEqual(vivienda.participaciones.filter(rol='PROPIETARIO_ADMIN', activa=True).count(), 1)
        # Una autorización sembrada corresponde a un residente o trabajador de ese terreno.
        for autorizacion in AutorizacionAcceso.objects.select_related('punto_acceso').filter(
                punto_acceso__terreno__codigo__startswith='TER-S'):
            terreno = autorizacion.punto_acceso.terreno_id
            persona = autorizacion.persona
            self.assertTrue(
                persona.participaciones.filter(vivienda__terreno_id=terreno).exists()
                or persona.trabajos.filter(terreno_id=terreno).exists(),
                autorizacion,
            )
            autorizacion.full_clean()
            if autorizacion.punto_acceso.vivienda_id:
                self.assertTrue(persona.participaciones.filter(vivienda_id=autorizacion.punto_acceso.vivienda_id)
                                .exists())
        # Datos ficticios válidos según los modelos (emails, únicos, largos).
        for persona in Persona.objects.filter(codigo__startswith='PER-S'):
            persona.full_clean()
            self.assertTrue(persona.email.endswith('@example.com'))
        for trabajador in TrabajadorTerreno.objects.all():
            trabajador.full_clean()
        self.assertEqual(ParticipacionVivienda.objects.filter(vivienda__terreno__codigo__startswith='TER-S')
                         .exclude(persona__codigo__startswith='PER-S').count(), 0)

    def test_cada_intento_coincide_con_decidir_acceso(self):
        movil = IntentoAcceso.objects.filter(medio='movil')
        for intento in movil.select_related('persona', 'punto_acceso'):
            self.assertEqual((intento.resultado, intento.motivo),
                             decidir_acceso(intento.persona, intento.punto_acceso, intento.fecha_hora), intento.pk)
        # Hay variedad de motivos: todos los que puede dar decidir_acceso, no solo permitidos.
        Motivo = IntentoAcceso.Motivo
        self.assertEqual(set(movil.values_list('motivo', flat=True)),
                         {Motivo.AUTORIZADO, Motivo.SIN_AUTORIZACION, Motivo.AUTORIZACION_INACTIVA,
                          Motivo.AUTORIZACION_FUERA_DE_VIGENCIA, Motivo.ACCESO_INACTIVO})

    def test_invitaciones_de_ejemplo(self):
        Estado, Motivo = Invitacion.Estado, IntentoAcceso.Motivo
        diego = Persona.objects.get(usuario__username='diego')
        de_diego = {i.nombre_invitado: i.estado_efectivo() for i in Invitacion.objects.filter(solicitante=diego)}
        self.assertEqual(de_diego, {'Marta Diaz': 'VIGENTE', 'Jorge Vera': 'VENCIDA', 'Luis Pinto': 'REVOCADA'})
        self.assertFalse(diego.intentos_de_invitados.exists())  # Sin intentos en TER-001.
        masivas = Invitacion.objects.exclude(solicitante=diego)
        self.assertEqual({i.estado_efectivo() for i in masivas}, {'VIGENTE', 'UTILIZADA', 'REVOCADA', 'VENCIDA'})
        self.assertEqual(set(IntentoAcceso.objects.filter(medio='qr').values_list('motivo', flat=True)),
                         {Motivo.INVITACION_VIGENTE, Motivo.INVITACION_VENCIDA, Motivo.INVITACION_REVOCADA,
                          Motivo.INVITACION_UTILIZADA, Motivo.ACCESO_INCORRECTO, Motivo.CODIGO_DESCONOCIDO})
        # Cada código es distinto, y ninguno aparece en el historial.
        codigos = list(Invitacion.objects.values_list('codigo', flat=True))
        self.assertEqual(len(set(codigos)), len(codigos))
        texto = str(list(IntentoAcceso.objects.values_list()))
        self.assertFalse([c for c in codigos if c in texto])
        # Los solicitantes masivos pueden invitar en ese portón (PROPIETARIO_ADMIN con autorización vigente).
        from django.utils import timezone
        from accesos.invitaciones import puede_invitar
        for invitacion in masivas.select_related('punto_acceso__terreno', 'solicitante'):
            self.assertTrue(puede_invitar(invitacion.solicitante, invitacion.punto_acceso, timezone.now()))
        self.assertEqual(Invitacion.objects.filter(estado=Estado.UTILIZADA).count(), 4)

    def test_historial_con_varias_paginas_para_ana_y_diego(self):
        ana = Persona.objects.get(usuario__username='ana')
        diego = Persona.objects.get(usuario__username='diego')
        self.assertGreaterEqual(IntentoAcceso.objects.filter(punto_acceso__terreno__administrador=ana).count(), 25)
        self.assertGreater(diego.intentos.count(), 10)
        # Nadie más tiene intentos en TER-003: Diego, que lo administra, ve solo los suyos.
        self.assertFalse(IntentoAcceso.objects.filter(punto_acceso__terreno__codigo='TER-003')
                         .exclude(persona=diego).exists())

    def test_las_fechas_sembradas_estan_en_la_ventana(self):
        fechas = IntentoAcceso.objects.filter(persona__codigo__startswith='PER-S').values_list('fecha_hora', flat=True)
        self.assertTrue(all('2026-10-01' <= f.astimezone(ZONA).date().isoformat() <= '2026-11-30' for f in fechas))
