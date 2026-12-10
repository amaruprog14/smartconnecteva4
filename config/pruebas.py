"""Escenario común para los tests de permisos y de la operación del negocio.

- staff: cuenta is_staff, sin persona.
- ana: administra T1 y T2.
- diego: administra T3 y es PROPIETARIO_ADMIN de V1 (Casa 1, en T1).
- carla: sin cuenta, ARRENDATARIO de V1.
- sofia: cuenta y persona, sin terrenos ni viviendas.
- sin_persona: cuenta sin persona vinculada.
- Puntos: P1 común de T1, P2 de V1 y P3 común de T3.

agregar_control_accesos(e) suma lo necesario para intentos e historial:
- tomas: cuenta y persona, trabajador de T1 sin vivienda, autorizado en P1.
- diego: autorizado en P1, P2 y P5; sin autorización en P4.
- P4 "Puerta peatonal" (común de T1) y P5 "Porton de servicio" (T1, inactivo).

Las cuentas no tienen contraseña: los tests usan force_authenticate. El login
real con JWT se prueba en personas/tests.py.
"""
from types import SimpleNamespace
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient
from accesos.models import AutorizacionAcceso, PuntoAcceso
from personas.models import Persona
from terrenos.models import Terreno, TrabajadorTerreno
from viviendas.models import ParticipacionVivienda, Vivienda


def crear_escenario():
    User = get_user_model()
    e = SimpleNamespace()
    e.u_staff = User.objects.create_user('staff', is_staff=True)
    e.u_ana = User.objects.create_user('ana')
    e.u_diego = User.objects.create_user('diego')
    e.u_sofia = User.objects.create_user('sofia')
    e.u_sin_persona = User.objects.create_user('sin_persona')

    e.ana = Persona.objects.create(codigo='P-ANA', nombres='Ana', apellidos='Rojas', email='ana@example.com',
                                   usuario=e.u_ana)
    e.diego = Persona.objects.create(codigo='P-DIEGO', nombres='Diego', apellidos='Soto',
                                     email='diego@example.com', usuario=e.u_diego)
    e.carla = Persona.objects.create(codigo='P-CARLA', nombres='Carla', apellidos='Fuentes',
                                     email='carla@example.com')
    e.sofia = Persona.objects.create(codigo='P-SOFIA', nombres='Sofia', apellidos='Vidal',
                                     email='sofia@example.com', usuario=e.u_sofia)

    e.t1 = Terreno.objects.create(codigo='T1', nombre='Terreno 1', direccion='Calle 1', administrador=e.ana)
    e.t2 = Terreno.objects.create(codigo='T2', nombre='Terreno 2', direccion='Calle 2', administrador=e.ana)
    e.t3 = Terreno.objects.create(codigo='T3', nombre='Terreno 3', direccion='Calle 3', administrador=e.diego)

    e.v1 = Vivienda.objects.create(terreno=e.t1, identificador='Casa 1', tipo=Vivienda.Tipo.CASA)
    e.v3 = Vivienda.objects.create(terreno=e.t3, identificador='Depto 101', tipo=Vivienda.Tipo.DEPARTAMENTO)
    Rol = ParticipacionVivienda.Rol
    e.pa_diego = ParticipacionVivienda.objects.create(persona=e.diego, vivienda=e.v1, rol=Rol.PROPIETARIO_ADMIN)
    ParticipacionVivienda.objects.create(persona=e.carla, vivienda=e.v1, rol=Rol.ARRENDATARIO)

    e.p1 = PuntoAcceso.objects.create(terreno=e.t1, nombre='Porton', tipo=PuntoAcceso.Tipo.PORTON)
    e.p2 = PuntoAcceso.objects.create(terreno=e.t1, vivienda=e.v1, nombre='Puerta Casa 1',
                                      tipo=PuntoAcceso.Tipo.PUERTA)
    e.p3 = PuntoAcceso.objects.create(terreno=e.t3, nombre='Porton T3', tipo=PuntoAcceso.Tipo.PORTON)
    return e


def agregar_control_accesos(e):
    e.u_tomas = get_user_model().objects.create_user('tomas')
    e.tomas = Persona.objects.create(codigo='P-TOMAS', nombres='Tomas', apellidos='Muñoz',
                                     email='tomas@example.com', usuario=e.u_tomas)
    TrabajadorTerreno.objects.create(persona=e.tomas, terreno=e.t1, funcion='Conserje')
    e.p4 = PuntoAcceso.objects.create(terreno=e.t1, nombre='Puerta peatonal', tipo=PuntoAcceso.Tipo.PUERTA)
    e.p5 = PuntoAcceso.objects.create(terreno=e.t1, nombre='Porton de servicio', tipo=PuntoAcceso.Tipo.PORTON,
                                      activo=False)
    e.aut_diego_p1 = AutorizacionAcceso.objects.create(persona=e.diego, punto_acceso=e.p1)
    AutorizacionAcceso.objects.create(persona=e.diego, punto_acceso=e.p2)
    AutorizacionAcceso.objects.create(persona=e.diego, punto_acceso=e.p5)
    AutorizacionAcceso.objects.create(persona=e.tomas, punto_acceso=e.p1)
    return e


def cliente(usuario):
    """APIClient autenticado como el usuario indicado."""
    client = APIClient()
    client.force_authenticate(usuario)
    return client


def resultados(response):
    """Registros de la página de un listado: todos los listados vienen paginados."""
    return response.data['results']


def ids(response):
    return sorted(item['id'] for item in resultados(response))
