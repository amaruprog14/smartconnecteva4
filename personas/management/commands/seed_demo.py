"""Semillas masivas para probar el historial y los listados con volumen.

Primero ejecuta cargar_demo (cuentas y escenarios base) y después agrega datos
ficticios hasta llegar a unos 100 registros por tabla maestra, con sus
relaciones: participaciones, trabajadores, autorizaciones e intentos.

Todo es determinista e idempotente:
- random.Random con semilla fija: cada ejecución genera exactamente lo mismo.
- Códigos estables (PER-S001, TER-S001, RFID-0001...) y update_or_create o
  get_or_create sobre claves naturales: una segunda ejecución no cambia ningún conteo.
- Los intentos tienen fechas fijas entre el 1 de octubre y el 30 de noviembre
  de 2026 (hora de Chile) y su resultado sale de decidir_acceso(), la misma
  regla que usa la API.
"""
import random
import unicodedata
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone
from accesos.models import (
    AutorizacionAcceso, Credencial, Dispositivo, IntentoAcceso, Invitacion, PuntoAcceso, RegistroDuracion,
)
from accesos.operaciones import CONTEXTO_MOVIL
from accesos.operaciones import decidir_por_credencial
from accesos.reglas import decidir_acceso
from personas.management.commands.cargar_demo import texto_clave
from personas.models import Persona
from terrenos.models import OperadorTerreno, Terreno, TrabajadorTerreno
from viviendas.models import ParticipacionVivienda, Vivienda

SEMILLA = 20261201
ZONA = ZoneInfo('America/Santiago')
# Ventana de los intentos sembrados: 61 días desde el 1 de octubre de 2026.
ANCLA = datetime(2026, 10, 1, tzinfo=ZONA)
MINUTOS_VENTANA = 61 * 24 * 60
# Autorizaciones vencidas el 31 de octubre o que recién empiezan el 15 de noviembre:
# dan intentos permitidos y fuera de vigencia según la fecha.
VENCE = datetime(2026, 10, 31, 23, 59, tzinfo=ZONA)
EMPIEZA = datetime(2026, 11, 15, tzinfo=ZONA)
# Invitaciones de la carga masiva: un día por caso desde el 22 de noviembre de 2026.
INICIO_INVITACIONES = datetime(2026, 11, 22, 10, 0, tzinfo=ZONA)

# Con lo de cargar_demo (6 personas, 3 terrenos, 3 viviendas y 5 puntos) quedan unos 100 por tabla.
N_PERSONAS = 94
N_TERRENOS = 92
N_TERRENOS_CON_DOS_VIVIENDAS = 5
N_PUERTAS = 8
N_TRABAJADORES = 30
N_INTENTOS_DEMO = 30  # Diego y Tomas en TER-001: historial de Ana y de Diego con varias páginas.
N_INTENTOS = 254
# Credenciales de las personas sembradas, sin usar el generador aleatorio (así los demás datos no
# cambian): RFID-0007 en adelante, según el número de PER-Sxxx. Sin credencial una de cada 20;
# bloqueadas una de cada 15 y revocadas una de cada 23.
DESFASE_RFID = 6

NOMBRES = [
    'Agustina', 'Benjamín', 'Camila', 'Catalina', 'Constanza', 'Cristóbal', 'Daniela', 'Felipe', 'Fernanda',
    'Florencia', 'Francisca', 'Gabriel', 'Ignacio', 'Isidora', 'Javiera', 'Joaquín', 'José', 'Josefa', 'Juan',
    'Lucas', 'Martina', 'Matías', 'Maximiliano', 'Nicolás', 'Paula', 'Rodrigo', 'Sebastián', 'Valentina',
    'Vicente', 'Antonia',
]
APELLIDOS = [
    'González', 'Muñoz', 'Rojas', 'Díaz', 'Pérez', 'Soto', 'Contreras', 'Silva', 'Martínez', 'Sepúlveda',
    'Morales', 'Rodríguez', 'López', 'Fuentes', 'Hernández', 'Torres', 'Araya', 'Flores', 'Espinoza',
    'Valenzuela', 'Castillo', 'Tapia', 'Reyes', 'Gutiérrez', 'Castro', 'Pizarro', 'Álvarez', 'Vásquez',
    'Sánchez', 'Fernández',
]
LUGARES = [
    'Los Quillayes', 'Los Maitenes', 'Las Araucarias', 'Los Peumos', 'Los Boldos', 'Los Espinos', 'Las Lengas',
    'Los Coigües', 'Los Canelos', 'Los Robles', 'Los Litres', 'Los Arrayanes', 'Los Molles', 'Las Pataguas',
]
FUNCIONES = ['Conserje', 'Jardinero', 'Guardia', 'Auxiliar de aseo', 'Mantención']
ROLES_NO_ADMIN = [
    ParticipacionVivienda.Rol.PROPIETARIO, ParticipacionVivienda.Rol.ARRENDATARIO,
    ParticipacionVivienda.Rol.CONVIVIENTE,
]
PUNTO_COMUN = 'Porton principal'
MODELOS = [
    ('Usuarios', get_user_model()), ('Personas', Persona), ('Terrenos', Terreno), ('Viviendas', Vivienda),
    ('Participaciones', ParticipacionVivienda), ('Puntos de acceso', PuntoAcceso),
    ('Trabajadores', TrabajadorTerreno), ('Autorizaciones', AutorizacionAcceso), ('Credenciales', Credencial),
    ('Intentos', IntentoAcceso), ('Dispositivos', Dispositivo), ('Operadores', OperadorTerreno),
    ('Invitaciones', Invitacion), ('Registros duración', RegistroDuracion),
]


def sin_tildes(texto):
    return unicodedata.normalize('NFKD', texto).encode('ascii', 'ignore').decode().lower().replace(' ', '')


def conteos():
    return {nombre: modelo.objects.count() for nombre, modelo in MODELOS}


def estado_credencial(numero):
    """Estado de la credencial de PER-S{numero}, o None si esa persona no tiene credencial."""
    if numero % 20 == 0:
        return None
    if numero % 15 == 0:
        return Credencial.Estado.BLOQUEADA
    if numero % 23 == 0:
        return Credencial.Estado.REVOCADA
    return Credencial.Estado.ACTIVA


def generar_plan():
    """Decide todos los datos en memoria, sin leer la BD: misma semilla, mismo plan."""
    rng = random.Random(SEMILLA)
    plan = {}

    plan['personas'] = []
    for i in range(1, N_PERSONAS + 1):
        nombre, paterno, materno = rng.choice(NOMBRES), rng.choice(APELLIDOS), rng.choice(APELLIDOS)
        plan['personas'].append({
            'codigo': f'PER-S{i:03d}', 'nombres': nombre, 'apellidos': f'{paterno} {materno}',
            'email': f'{sin_tildes(nombre)}.{sin_tildes(paterno)}.s{i:03d}@example.com',
        })
    codigos_persona = [p['codigo'] for p in plan['personas']]

    plan['terrenos'] = []
    for j in range(1, N_TERRENOS + 1):
        plan['terrenos'].append({
            'codigo': f'TER-S{j:03d}', 'nombre': f'Condominio {rng.choice(LUGARES)} {j}',
            'direccion': f'Pasaje Ficticio {100 + 10 * j}', 'administrador': rng.choice(codigos_persona),
        })
    codigos_terreno = [t['codigo'] for t in plan['terrenos']]

    # Viviendas: una por terreno y dos en algunos. Clave: (terreno, identificador).
    con_dos = set(rng.sample(codigos_terreno, N_TERRENOS_CON_DOS_VIVIENDAS))
    plan['viviendas'] = []
    for terreno in codigos_terreno:
        es_casa = rng.random() < 0.6
        for k in range(1, 3 if terreno in con_dos else 2):
            identificador = f'Casa {k}' if es_casa else f'Depto {100 + k}'
            tipo = Vivienda.Tipo.CASA if es_casa else Vivienda.Tipo.DEPARTAMENTO
            plan['viviendas'].append({'terreno': terreno, 'identificador': identificador, 'tipo': tipo})

    # Cada vivienda: un PROPIETARIO_ADMIN y de 0 a 2 personas más (en promedio menos de 1).
    plan['participaciones'] = []
    for vivienda in plan['viviendas']:
        clave = (vivienda['terreno'], vivienda['identificador'])
        admin, *otros = rng.sample(codigos_persona, 1 + rng.choice([0, 0, 1, 1, 2]))
        plan['participaciones'].append((admin, clave, ParticipacionVivienda.Rol.PROPIETARIO_ADMIN))
        plan['participaciones'] += [(otro, clave, rng.choice(ROLES_NO_ADMIN)) for otro in otros]

    # Puntos: un portón común por terreno y la puerta de algunas viviendas. Clave: (terreno, nombre).
    plan['puertas'] = rng.sample([(v['terreno'], v['identificador']) for v in plan['viviendas']], N_PUERTAS)

    plan['trabajadores'] = {}
    while len(plan['trabajadores']) < N_TRABAJADORES:
        par = (rng.choice(codigos_persona), rng.choice(codigos_terreno))
        if par not in plan['trabajadores']:
            plan['trabajadores'][par] = rng.choice(FUNCIONES)

    # Autorizaciones: residentes en el portón de su terreno y en la puerta de su vivienda;
    # trabajadores en el portón de su terreno. Algunas inactivas, vencidas o que empiezan después.
    puerta_de = {vivienda: (vivienda[0], f'Puerta {vivienda[1]}') for vivienda in plan['puertas']}
    pares = []
    for persona, vivienda, _ in plan['participaciones']:
        pares.append((persona, (vivienda[0], PUNTO_COMUN)))
        if vivienda in puerta_de:
            pares.append((persona, puerta_de[vivienda]))
    pares += [(persona, (terreno, PUNTO_COMUN)) for persona, terreno in plan['trabajadores']]
    plan['autorizaciones'] = {}
    for par in pares:
        if par in plan['autorizaciones']:
            continue
        azar = rng.random()
        estado = {'activa': True, 'valida_desde': None, 'valida_hasta': None}
        if azar < 0.06:
            estado['activa'] = False
        elif azar < 0.14:
            estado['valida_hasta'] = VENCE
        elif azar < 0.20:
            estado['valida_desde'] = EMPIEZA
        plan['autorizaciones'][par] = estado

    # Intentos: casos de la demo en TER-001, intentos de personas autorizadas y algunos de
    # personas en portones de otros terrenos (sin autorización). Clave: (persona, punto, fecha).
    fecha = lambda: ANCLA + timedelta(minutes=rng.randrange(MINUTOS_VENTANA))
    demo = [
        ('PER-002', ('TER-001', 'Porton principal')), ('PER-002', ('TER-001', 'Puerta Casa 1')),
        ('PER-002', ('TER-001', 'Puerta peatonal')), ('PER-002', ('TER-001', 'Porton de servicio')),
        ('PER-006', ('TER-001', 'Porton principal')), ('PER-006', ('TER-001', 'Puerta peatonal')),
    ]
    autorizados = list(plan['autorizaciones'])
    intentos = [(*rng.choice(demo), fecha()) for _ in range(N_INTENTOS_DEMO)]
    for _ in range(N_INTENTOS):
        if rng.random() < 0.1:
            persona, punto = rng.choice(codigos_persona), (rng.choice(codigos_terreno), PUNTO_COMUN)
        else:
            persona, punto = rng.choice(autorizados)
        intentos.append((persona, punto, fecha()))
    plan['intentos'] = list(dict.fromkeys(intentos))  # Sin repetidos y en el mismo orden.
    return plan


class Command(BaseCommand):
    help = 'Ejecuta cargar_demo y agrega ~100 registros por tabla maestra con su historial, sin duplicarlos.'

    @transaction.atomic
    def handle(self, *args, **options):
        call_command('cargar_demo', verbosity=options['verbosity'])
        plan = generar_plan()

        personas = {p.codigo: p for p in Persona.objects.filter(codigo__in=['PER-002', 'PER-006'])}
        for datos in plan['personas']:
            personas[datos['codigo']], _ = Persona.objects.update_or_create(
                codigo=datos['codigo'],
                defaults={k: datos[k] for k in ('nombres', 'apellidos', 'email')},
            )

        for numero in range(1, N_PERSONAS + 1):
            estado = estado_credencial(numero)
            if estado is not None:
                Credencial.objects.get_or_create(uid=f'RFID-{numero + DESFASE_RFID:04d}', defaults={
                    'persona': personas[f'PER-S{numero:03d}'], 'estado': estado,
                })

        terrenos = {t.codigo: t for t in Terreno.objects.filter(codigo='TER-001')}
        for datos in plan['terrenos']:
            terrenos[datos['codigo']], _ = Terreno.objects.update_or_create(codigo=datos['codigo'], defaults={
                'nombre': datos['nombre'], 'direccion': datos['direccion'],
                'administrador': personas[datos['administrador']],
            })

        viviendas = {}
        for datos in plan['viviendas']:
            clave = (datos['terreno'], datos['identificador'])
            viviendas[clave], _ = Vivienda.objects.update_or_create(
                terreno=terrenos[datos['terreno']], identificador=datos['identificador'],
                defaults={'tipo': datos['tipo']},
            )

        for persona, vivienda, rol in plan['participaciones']:
            ParticipacionVivienda.objects.update_or_create(
                persona=personas[persona], vivienda=viviendas[vivienda], defaults={'rol': rol, 'activa': True},
            )

        puntos = {(p.terreno.codigo, p.nombre): p for p in PuntoAcceso.objects.filter(terreno__codigo='TER-001')}
        for terreno in (t['codigo'] for t in plan['terrenos']):
            puntos[(terreno, PUNTO_COMUN)], _ = PuntoAcceso.objects.update_or_create(
                terreno=terrenos[terreno], nombre=PUNTO_COMUN,
                defaults={'tipo': PuntoAcceso.Tipo.PORTON, 'vivienda': None, 'activo': True},
            )
        for terreno, identificador in plan['puertas']:
            nombre = f'Puerta {identificador}'
            puntos[(terreno, nombre)], _ = PuntoAcceso.objects.update_or_create(
                terreno=terrenos[terreno], nombre=nombre,
                defaults={'tipo': PuntoAcceso.Tipo.PUERTA, 'vivienda': viviendas[(terreno, identificador)],
                          'activo': True},
            )

        for (persona, terreno), funcion in plan['trabajadores'].items():
            TrabajadorTerreno.objects.update_or_create(
                persona=personas[persona], terreno=terrenos[terreno], defaults={'funcion': funcion, 'activo': True},
            )

        for (persona, punto), estado in plan['autorizaciones'].items():
            AutorizacionAcceso.objects.update_or_create(
                persona=personas[persona], punto_acceso=puntos[punto], defaults=estado,
            )

        for persona, punto, fecha_hora in plan['intentos']:
            resultado, motivo = decidir_acceso(personas[persona], puntos[punto], fecha_hora)
            IntentoAcceso.objects.update_or_create(
                persona=personas[persona], punto_acceso=puntos[punto], fecha_hora=fecha_hora,
                defaults={'medio': IntentoAcceso.Medio.MOVIL, 'contexto_proximidad': CONTEXTO_MOVIL,
                          'resultado': resultado, 'motivo': motivo},
            )

        self.invitaciones(plan, personas, puntos)

        if options['verbosity'] > 0:
            self.resumen()

    def invitaciones(self, plan, personas, puntos):
        """Invitaciones e intentos qr en terrenos de la carga masiva (TER-S): no tocan TER-001 a TER-003.

        Se eligen, sin el generador aleatorio, los 4 primeros PROPIETARIO_ADMIN (por código de
        terreno) con autorización activa y sin fechas en el portón de su terreno: son quienes pueden
        invitar allí. Cada caso tiene fechas fijas de noviembre de 2026 y se crea una sola vez.
        """
        Estado, Motivo, Resultado = Invitacion.Estado, IntentoAcceso.Motivo, IntentoAcceso.Resultado
        sin_limites = {'activa': True, 'valida_desde': None, 'valida_hasta': None}
        elegidos = sorted(
            (vivienda[0], persona) for persona, vivienda, rol in plan['participaciones']
            if rol == ParticipacionVivienda.Rol.PROPIETARIO_ADMIN
            and plan['autorizaciones'].get((persona, (vivienda[0], PUNTO_COMUN))) == sin_limites
        )
        elegidos = list(dict.fromkeys(elegidos))[:4]
        for n, (terreno, persona) in enumerate(elegidos):
            solicitante, porton = personas[persona], puntos[(terreno, PUNTO_COMUN)]
            base = INICIO_INVITACIONES + timedelta(days=n)
            usada = self.invitacion(solicitante, f'Invitado S{n + 1} usado', porton, Estado.UTILIZADA, base, 60)
            self.intento_qr(porton, usada, base + timedelta(minutes=15), Resultado.PERMITIDO, Motivo.INVITACION_VIGENTE)
            if n == 0:
                vencida = self.invitacion(solicitante, 'Invitado S1 atrasado', porton, Estado.VIGENTE, base, 30)
                self.intento_qr(porton, vencida, base + timedelta(minutes=45), Resultado.DENEGADO,
                                Motivo.INVITACION_VENCIDA)
                self.invitacion(solicitante, 'Invitado S1 por llegar', porton, Estado.VIGENTE, None, 1440)
            elif n == 1:
                revocada = self.invitacion(solicitante, 'Invitado S2 revocado', porton, Estado.REVOCADA, base, 60)
                self.intento_qr(porton, revocada, base + timedelta(minutes=20), Resultado.DENEGADO,
                                Motivo.INVITACION_REVOCADA)
            elif n == 2:
                self.intento_qr(porton, usada, base + timedelta(minutes=30), Resultado.DENEGADO,
                                Motivo.INVITACION_UTILIZADA)
            else:
                # El invitado fue al portón de otro terreno de la carga masiva, y alguien probó un código inventado.
                otro = puntos[(elegidos[0][0], PUNTO_COMUN)]
                self.intento_qr(otro, usada, base + timedelta(minutes=5), Resultado.DENEGADO, Motivo.ACCESO_INCORRECTO)
                self.intento_qr(porton, None, base + timedelta(minutes=40), Resultado.DENEGADO,
                                Motivo.CODIGO_DESCONOCIDO)

    def invitacion(self, solicitante, nombre, punto, estado, emitida, minutos):
        existente = Invitacion.objects.filter(solicitante=solicitante, nombre_invitado=nombre, punto_acceso=punto).first()
        if existente:
            return existente  # Conserva su código y sus fechas.
        invitacion = Invitacion(solicitante=solicitante, nombre_invitado=nombre, punto_acceso=punto, estado=estado,
                                emitida_en=emitida or timezone.now(), duracion_minutos=minutos)
        invitacion.calcular_vencimiento()
        if estado == Invitacion.Estado.UTILIZADA:
            invitacion.utilizada_en = invitacion.emitida_en + timedelta(minutes=15)
        elif estado == Invitacion.Estado.REVOCADA:
            invitacion.revocada_en = invitacion.emitida_en + timedelta(minutes=10)
        invitacion.save()
        return invitacion

    def intento_qr(self, punto, invitacion, fecha_hora, resultado, motivo):
        """Intento por qr con fecha fija: sin persona, con la invitación y su solicitante; nunca el código."""
        IntentoAcceso.objects.update_or_create(
            punto_acceso=punto, fecha_hora=fecha_hora, medio=IntentoAcceso.Medio.QR, defaults={
                'persona': None, 'resultado': resultado, 'motivo': motivo, 'invitacion': invitacion,
                'invitado_nombre': invitacion.nombre_invitado if invitacion else None,
                'solicitante': invitacion.solicitante if invitacion else None,
            },
        )

    def resumen(self):
        self.stdout.write('')
        self.stdout.write(f'{"Modelo":<18}{"Registros":>10}')
        self.stdout.write('-' * 28)
        for nombre, cantidad in conteos().items():
            self.stdout.write(f'{nombre:<18}{cantidad:>10}')

        punto = lambda nombre: PuntoAcceso.objects.get(terreno__codigo='TER-001', nombre=nombre)
        persona = lambda usuario: Persona.objects.get(usuario__username=usuario)
        principal, peatonal, servicio = punto('Porton principal'), punto('Puerta peatonal'), punto('Porton de servicio')
        self.stdout.write('')
        self.stdout.write(f'Cuentas (clave {texto_clave()}): staff, ana, diego, sofia, tomas y olga (operadora de TER-001).')
        self.stdout.write(f'TER-001: Porton principal id={principal.pk}, Puerta peatonal id={peatonal.pk}, '
                          f'Porton de servicio id={servicio.pk} (inactivo).')
        ahora = timezone.now()
        for usuario, objetivo in [('diego', principal), ('diego', peatonal), ('diego', servicio),
                                  ('tomas', principal), ('sofia', principal)]:
            resultado, motivo = decidir_acceso(persona(usuario), objetivo, ahora)
            self.stdout.write(f'  POST {{"acceso": {objetivo.pk}}} como {usuario:<6} -> {resultado} / {motivo}')
        self.stdout.write('Lectores (header X-Dispositivo-Clave; claves: DISPOSITIVO_CLAVE_DEMO + "-principal" '
                          'o "-peatonal", o la clave mostrada al crearlos):')
        for dispositivo in Dispositivo.objects.select_related('punto_acceso').filter(punto_acceso__terreno__codigo='TER-001'):
            self.stdout.write(f'  {dispositivo.nombre} -> {dispositivo.punto_acceso.nombre} id={dispositivo.punto_acceso_id}')
        for uid in ('RFID-0002', 'RFID-0006', 'RFID-9002', 'RFID-0005', 'RFID-NOEXISTE'):
            credencial = Credencial.objects.select_related('persona').filter(uid=uid).first()
            resultado, motivo = decidir_por_credencial(credencial, principal, ahora)
            titular = credencial.persona if credencial else 'sin titular'
            self.stdout.write(f'  POST /api/accesos/uid/ {{"uid": "{uid}"}} en Porton principal ({titular}) '
                              f'-> {resultado} / {motivo}')
        ana = persona('ana')
        self.stdout.write(
            f'Historial: Ana ve {IntentoAcceso.objects.filter(punto_acceso__terreno__administrador=ana).count()} '
            f'intentos de sus terrenos; Diego tiene {persona("diego").intentos.count()} intentos propios.'
        )
        self.stdout.write('Invitaciones QR (los códigos no se imprimen: los ven el solicitante y el administrador en la API):')
        diego_p = persona('diego')
        for inv in Invitacion.objects.filter(solicitante=diego_p).order_by('id'):
            self.stdout.write(f'  Diego invita a {inv.nombre_invitado} en {inv.punto_acceso.nombre} (TER-001): '
                              f'{inv.estado_efectivo(ahora)}, {inv.duracion_minutos} min')
        self.stdout.write('  Diego (PROPIETARIO_ADMIN de Casa 1, autorizado en Porton principal) puede invitar ahí; '
                          'Sofia, Tomas y Olga no pueden invitar (403). Ana administra TER-001 y ajusta duraciones '
                          f'(predeterminado actual: {principal.terreno.duracion_invitacion_minutos} min).')
        qr = IntentoAcceso.objects.filter(medio=IntentoAcceso.Medio.QR)
        self.stdout.write(f'  Carga masiva: {Invitacion.objects.exclude(solicitante=diego_p).count()} invitaciones y '
                          f'{qr.count()} intentos qr en terrenos TER-S ('
                          + ', '.join(sorted(set(qr.values_list('motivo', flat=True)))) + ').')
        self.stdout.write(self.style.SUCCESS('Semillas listas. Repetir seed_demo no cambia los conteos.'))
