from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from accesos.models import AutorizacionAcceso, Credencial, Dispositivo, IntentoAcceso, PuntoAcceso
from accesos.operaciones import CONTEXTO_MOVIL
from accesos.reglas import decidir_acceso
from personas.models import Persona
from terrenos.models import OperadorTerreno, Terreno, TrabajadorTerreno
from viviendas.models import ParticipacionVivienda, Vivienda

# Contraseña de todas las cuentas de demostración: SEED_CLAVE_DEMO del entorno.
# En local, si no se define, es Demo1234!; con DEBUG=False no tiene valor por defecto.
# El comando la lee de settings al ejecutarse; esta constante la usan los tests.
CLAVE_DEMO = settings.SEED_CLAVE_DEMO
Rol = ParticipacionVivienda.Rol
# Historial base con fechas fijas (hora de Chile): repetir el comando no crea intentos nuevos.
INICIO_HISTORIAL = datetime(2026, 11, 2, 7, 30, tzinfo=ZoneInfo('America/Santiago'))
# Lectores de TER-001: (nombre, punto, sufijo de la clave de demo).
DISPOSITIVOS = [
    ('Lector Porton principal', 'Porton principal', 'principal'),
    ('Lector Puerta peatonal', 'Puerta peatonal', 'peatonal'),
]
# Tarjeta anterior de Diego, bloqueada: Diego tiene autorización, así que el rechazo es por la credencial.
UID_BLOQUEADA = 'RFID-9002'


def clave_demo_dispositivo(sufijo):
    """Clave de demo de un lector: DISPOSITIVO_CLAVE_DEMO + "-" + sufijo, o None si la variable está vacía.

    Cada lector necesita una clave distinta (la clave identifica al dispositivo), por eso
    se agrega el sufijo: con DISPOSITIVO_CLAVE_DEMO=abc, las claves son abc-principal y
    abc-peatonal.
    """
    base = settings.DISPOSITIVO_CLAVE_DEMO
    return f'{base}-{sufijo}' if base else None


def texto_clave():
    """La clave se muestra en local; en el servidor solo se indica de dónde sale."""
    return settings.SEED_CLAVE_DEMO if settings.DEBUG else 'definida en SEED_CLAVE_DEMO'


class Command(BaseCommand):
    help = 'Carga o actualiza datos ficticios y cuentas de prueba sin duplicarlos.'

    def cuenta(self, username, staff=False):
        usuario, _ = get_user_model().objects.get_or_create(username=username)
        usuario.is_staff = staff
        usuario.is_superuser = staff  # El staff de la demo también puede entrar a /admin/.
        usuario.set_password(settings.SEED_CLAVE_DEMO)
        usuario.save()
        return usuario

    def persona(self, codigo, nombres, apellidos, email, usuario=None):
        persona, _ = Persona.objects.update_or_create(codigo=codigo, defaults={
            'nombres': nombres, 'apellidos': apellidos, 'email': email, 'usuario': usuario,
        })
        return persona

    @transaction.atomic
    def handle(self, *args, **options):
        if not settings.SEED_CLAVE_DEMO:
            raise CommandError('Falta SEED_CLAVE_DEMO en el .env: con DEBUG=False las cuentas de demo '
                               'necesitan una contraseña propia (distinta de la del README).')
        self.cuenta('staff', staff=True)
        ana = self.persona('PER-001', 'Ana', 'Rojas', 'ana@example.com', self.cuenta('ana'))
        diego = self.persona('PER-002', 'Diego', 'Soto', 'diego@example.com', self.cuenta('diego'))
        carla = self.persona('PER-003', 'Carla', 'Fuentes', 'carla@example.com')
        pedro = self.persona('PER-004', 'Pedro', 'Lagos', 'pedro@example.com')
        # Persona con cuenta pero sin terrenos ni viviendas: muestra listados vacíos y 403.
        sofia = self.persona('PER-005', 'Sofia', 'Vidal', 'sofia@example.com', self.cuenta('sofia'))
        # Trabajador sin vivienda: entra por su autorización, no por una participación.
        tomas = self.persona('PER-006', 'Tomas', 'Muñoz', 'tomas@example.com', self.cuenta('tomas'))
        # Operadora de TER-001: consulta el terreno, sus viviendas, puntos, personas e historial, sin modificar.
        # No tiene credencial: RFID-0007 en adelante son de las personas de seed_demo.
        olga = self.persona('PER-007', 'Olga', 'Reyes', 'olga@example.com', self.cuenta('olga'))
        # Una credencial activa por persona de la demo: RFID-0001 es de PER-001, y así sucesivamente.
        # Se restablecen en cada ejecución: RFID-0002 (Diego) siempre queda ACTIVA para la demo del lector.
        # El historial sembrado es por móvil: las credenciales no participan en él.
        for numero, persona in enumerate([ana, diego, carla, pedro, sofia, tomas], start=1):
            Credencial.objects.update_or_create(uid=f'RFID-{numero:04d}', defaults={
                'persona': persona, 'estado': Credencial.Estado.ACTIVA,
            })
        Credencial.objects.update_or_create(uid=UID_BLOQUEADA, defaults={
            'persona': diego, 'estado': Credencial.Estado.BLOQUEADA,
        })

        # Ana administra dos terrenos; Diego, uno.
        terrenos = {}
        for codigo, nombre, direccion, administrador in [
            ('TER-001', 'Conjunto Los Aromos', 'Calle Ficticia 100', ana),
            ('TER-002', 'Conjunto Las Palmas', 'Calle Ficticia 200', ana),
            ('TER-003', 'Conjunto El Bosque', 'Calle Ficticia 300', diego),
        ]:
            terrenos[codigo], _ = Terreno.objects.update_or_create(codigo=codigo, defaults={
                'nombre': nombre, 'direccion': direccion, 'administrador': administrador,
            })

        # Casa 1 se crea primero: la colección de Apidog la usa como la primera vivienda de Diego.
        viviendas = {}
        for clave, terreno, identificador, tipo in [
            ('casa1', 'TER-001', 'Casa 1', Vivienda.Tipo.CASA),
            ('depto101', 'TER-003', 'Depto 101', Vivienda.Tipo.DEPARTAMENTO),
            ('casa5', 'TER-002', 'Casa 5', Vivienda.Tipo.CASA),
        ]:
            viviendas[clave], _ = Vivienda.objects.update_or_create(
                terreno=terrenos[terreno], identificador=identificador, defaults={'tipo': tipo},
            )

        for persona, vivienda, rol in [
            # Propietario administrador con un arrendatario y un conviviente.
            (diego, 'casa1', Rol.PROPIETARIO_ADMIN),
            (carla, 'casa1', Rol.ARRENDATARIO),
            (pedro, 'casa1', Rol.CONVIVIENTE),
            # Carla tiene viviendas en dos terrenos: arrendataria en TER-001 y propietaria en TER-003.
            (carla, 'depto101', Rol.PROPIETARIO),
            # Diego administra TER-003 y arrienda en TER-002.
            (diego, 'casa5', Rol.ARRENDATARIO),
        ]:
            ParticipacionVivienda.objects.update_or_create(
                persona=persona, vivienda=viviendas[vivienda], defaults={'rol': rol, 'activa': True},
            )

        # Accesos comunes (sin vivienda), uno privado de Casa 1 y uno inactivo.
        puntos = {}
        for terreno, nombre, tipo, vivienda, activo in [
            ('TER-001', 'Porton principal', PuntoAcceso.Tipo.PORTON, None, True),
            ('TER-001', 'Puerta peatonal', PuntoAcceso.Tipo.PUERTA, None, True),
            ('TER-001', 'Puerta Casa 1', PuntoAcceso.Tipo.PUERTA, viviendas['casa1'], True),
            ('TER-003', 'Porton El Bosque', PuntoAcceso.Tipo.PORTON, None, True),
            ('TER-001', 'Porton de servicio', PuntoAcceso.Tipo.PORTON, None, False),
        ]:
            puntos[nombre], _ = PuntoAcceso.objects.update_or_create(
                terreno=terrenos[terreno], nombre=nombre,
                defaults={'tipo': tipo, 'vivienda': vivienda, 'activo': activo},
            )

        claves_nuevas = self.dispositivos(puntos)
        OperadorTerreno.objects.update_or_create(persona=olga, terreno=terrenos['TER-001'], defaults={'activo': True})

        TrabajadorTerreno.objects.update_or_create(
            persona=tomas, terreno=terrenos['TER-001'], defaults={'funcion': 'Conserje', 'activo': True},
        )
        # Autorizaciones sin límite de fechas. Diego también está autorizado en el portón
        # inactivo, para mostrar que ACCESO_INACTIVO gana aunque tenga autorización.
        for persona, punto in [
            (diego, 'Porton principal'), (diego, 'Puerta Casa 1'), (diego, 'Porton de servicio'),
            (tomas, 'Porton principal'),
        ]:
            AutorizacionAcceso.objects.update_or_create(persona=persona, punto_acceso=puntos[punto], defaults={
                'activa': True, 'valida_desde': None, 'valida_hasta': None,
            })
        # Casos que dependen de NO tener autorización: se garantizan en cada ejecución.
        AutorizacionAcceso.objects.filter(persona=diego, punto_acceso=puntos['Puerta peatonal']).delete()
        AutorizacionAcceso.objects.filter(persona=sofia).delete()

        # Historial base: 12 intentos de Diego y 4 de Tomas en TER-001, uno cada 7 horas,
        # para que el historial de Diego tenga 2 páginas sin cargar las semillas masivas.
        recorrido = [
            (diego, 'Porton principal'), (diego, 'Puerta Casa 1'), (diego, 'Puerta peatonal'),
            (diego, 'Porton de servicio'),
        ] * 3 + [(tomas, 'Porton principal')] * 3 + [(tomas, 'Puerta peatonal')]
        for n, (persona, punto) in enumerate(recorrido):
            self.intento(persona, puntos[punto], INICIO_HISTORIAL + timedelta(hours=7 * n))

        if options['verbosity'] == 0:
            return
        for dispositivo, clave in claves_nuevas:
            # La única vez que se muestra: solo se guarda su hash.
            self.stdout.write(self.style.WARNING(
                f'Clave nueva de "{dispositivo.nombre}" (id={dispositivo.pk}): {clave} . Guárdala ahora: '
                'no se vuelve a mostrar. Para fijarla, define DISPOSITIVO_CLAVE_DEMO; para cambiarla, usa '
                '"Generar nueva clave" en Django Admin.'
            ))
        for codigo, terreno in terrenos.items():
            self.stdout.write(f'{codigo}: id={terreno.pk}, administrador={terreno.administrador}')
        self.stdout.write(self.style.SUCCESS(
            f'Datos ficticios listos. Cuentas staff, ana, diego, sofia, tomas y olga con clave {texto_clave()}. '
            f'Personas: Ana id={ana.pk}, Diego id={diego.pk}, Sofia id={sofia.pk}, Tomas id={tomas.pk}, '
            f'Olga id={olga.pk} (operadora de TER-001).'
        ))

    def dispositivos(self, puntos):
        """Un lector en Porton principal y otro en Puerta peatonal (TER-001), sin duplicarlos.

        Con DISPOSITIVO_CLAVE_DEMO, la clave de cada lector es esa variable más su sufijo y se
        restablece en cada ejecución. Sin la variable, se genera una clave aleatoria solo al
        crear el lector; las ejecuciones siguientes la conservan. Devuelve las claves generadas
        ahora, para mostrarlas una sola vez.
        """
        nuevas = []
        for nombre, punto, sufijo in DISPOSITIVOS:
            dispositivo = Dispositivo.objects.filter(nombre=nombre, punto_acceso=puntos[punto]).first()
            creado = dispositivo is None
            if creado:
                dispositivo = Dispositivo(nombre=nombre, punto_acceso=puntos[punto])
            clave = clave_demo_dispositivo(sufijo)
            if clave:
                dispositivo.establecer_clave(clave)
            elif creado:
                nuevas.append((dispositivo, dispositivo.generar_clave()))
            dispositivo.activo = True
            dispositivo.save()
        return nuevas

    def intento(self, persona, punto, fecha_hora):
        """Intento por móvil con fecha fija; el resultado sale de la misma regla que usa la API."""
        resultado, motivo = decidir_acceso(persona, punto, fecha_hora)
        IntentoAcceso.objects.update_or_create(
            persona=persona, punto_acceso=punto, fecha_hora=fecha_hora,
            defaults={'medio': IntentoAcceso.Medio.MOVIL, 'contexto_proximidad': CONTEXTO_MOVIL,
                      'resultado': resultado, 'motivo': motivo},
        )
