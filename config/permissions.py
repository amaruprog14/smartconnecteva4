"""Permisos por alcance de SmartConnect.

JWT solo identifica la cuenta (request.user). Estas clases deciden qué puede
hacer esa cuenta según su vínculo con el terreno o la vivienda:

- is_staff: acceso completo a los cuatro maestros.
- Administrador de un terreno: edita ese terreno (sin cambiar su administrador)
  y gestiona sus viviendas y puntos de acceso.
- Persona con participación activa en una vivienda: ve esa vivienda y su terreno.
- Operador activo de un terreno (OperadorTerreno): consulta las personas vinculadas al
  terreno, el terreno, sus viviendas, sus puntos de acceso y su historial. No crea,
  edita ni borra nada de ese terreno (403).
- Asignar personas a una vivienda (ver ParticipacionPermission): el staff
  asigna cualquier rol en cualquier vivienda; el propietario administrador
  activo de ESA vivienda asigna los roles no administradores. Administrar el
  terreno no da esa autoridad.

Los listados se filtran con las funciones filtrar_* desde get_queryset. En
detalle, edición y borrado el ViewSet busca entre todos los registros y
has_object_permission responde 403 si el objeto está fuera del alcance, en vez
de un 404 que ocultaría el motivo.
"""
from django.core.exceptions import ObjectDoesNotExist
from django.db.models import Q
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import SAFE_METHODS, BasePermission
from terrenos.models import OperadorTerreno
from viviendas.models import ParticipacionVivienda

SIN_PERSONA = 'Tu cuenta no está vinculada a una persona.'
PROPIETARIO_ADMIN = ParticipacionVivienda.Rol.PROPIETARIO_ADMIN


def persona_de(user):
    """Persona vinculada a la cuenta, o None si no tiene."""
    if not user or not user.is_authenticated:
        return None
    try:
        return user.persona
    except ObjectDoesNotExist:
        return None


def participa(persona, vivienda, rol=None):
    """True si la persona tiene una participación activa en la vivienda (con ese rol, si se indica)."""
    if persona is None:
        return False
    participaciones = vivienda.participaciones.filter(persona=persona, activa=True)
    if rol is not None:
        participaciones = participaciones.filter(rol=rol)
    return participaciones.exists()


def terrenos_operados(persona):
    """Ids de los terrenos que la persona opera con un OperadorTerreno activo (subconsulta)."""
    return OperadorTerreno.objects.filter(persona=persona, activo=True).values('terreno_id')


def opera(persona, terreno_id):
    """True si la persona es operadora activa de ese terreno."""
    return persona is not None and OperadorTerreno.objects.filter(
        persona=persona, terreno_id=terreno_id, activo=True).exists()


def vinculadas_a_terrenos(terrenos):
    """Q de Persona: vinculadas a esos terrenos (administrador, residente activo, trabajador u operador activo)."""
    return (
        Q(terrenos_administrados__in=terrenos)
        | Q(participaciones__vivienda__terreno__in=terrenos, participaciones__activa=True)
        | Q(trabajos__terreno__in=terrenos, trabajos__activo=True)
        | Q(operaciones__terreno__in=terrenos, operaciones__activo=True)
    )


SOLO_CONSULTA = 'Como operador de este terreno solo puedes consultar: no puedes crear, editar ni eliminar.'


# ---------------------------------------------------------------- listados

def filtrar_personas(queryset, user):
    """Staff: todas. Persona: la propia y, si opera terrenos, las personas vinculadas a ellos."""
    if user.is_staff:
        return queryset
    persona = persona_de(user)
    if persona is None:
        return queryset.filter(usuario=user)
    return queryset.filter(Q(usuario=user) | vinculadas_a_terrenos(terrenos_operados(persona))).distinct()


def filtrar_terrenos(queryset, user):
    """Terrenos que administra, donde tiene una vivienda o que opera."""
    if user.is_staff:
        return queryset
    persona = persona_de(user)
    if persona is None:
        return queryset.none()
    return queryset.filter(
        Q(administrador=persona)
        | Q(viviendas__participaciones__persona=persona, viviendas__participaciones__activa=True)
        | Q(pk__in=terrenos_operados(persona))
    ).distinct()


def filtrar_viviendas(queryset, user):
    """Viviendas de los terrenos que administra u opera, y aquellas donde participa."""
    if user.is_staff:
        return queryset
    persona = persona_de(user)
    if persona is None:
        return queryset.none()
    return queryset.filter(
        Q(terreno__administrador=persona)
        | Q(participaciones__persona=persona, participaciones__activa=True)
        | Q(terreno__in=terrenos_operados(persona))
    ).distinct()


def filtrar_puntos_acceso(queryset, user):
    """Puntos de acceso de los terrenos que administra u opera."""
    if user.is_staff:
        return queryset
    persona = persona_de(user)
    if persona is None:
        return queryset.none()
    return queryset.filter(Q(terreno__administrador=persona) | Q(terreno__in=terrenos_operados(persona)))


def filtrar_intentos(queryset, user):
    """Historial visible: los propios, los de sus invitados y los de los terrenos que administra u opera.

    Ser PROPIETARIO_ADMIN de una vivienda no da acceso al historial de otras
    personas: solo administrar u operar el terreno lo da.
    """
    if user.is_staff:
        return queryset
    persona = persona_de(user)
    if persona is None:
        return queryset.none()
    return queryset.filter(
        Q(persona=persona) | Q(punto_acceso__terreno__administrador=persona)
        | Q(punto_acceso__terreno__in=terrenos_operados(persona))
        # Quien invitó ve los intentos de sus invitaciones (el invitado no tiene cuenta).
        | Q(solicitante=persona)
    )


def filtrar_trabajadores(queryset, user):
    """Trabajos propios y los trabajadores de los terrenos que administra."""
    if user.is_staff:
        return queryset
    persona = persona_de(user)
    if persona is None:
        return queryset.none()
    return queryset.filter(Q(persona=persona) | Q(terreno__administrador=persona))


def filtrar_autorizaciones(queryset, user):
    """Autorizaciones propias y las de los puntos de los terrenos que administra."""
    if user.is_staff:
        return queryset
    persona = persona_de(user)
    if persona is None:
        return queryset.none()
    return queryset.filter(Q(persona=persona) | Q(punto_acceso__terreno__administrador=persona))


def filtrar_credenciales(queryset, user):
    """Solo las credenciales propias: administrar un terreno no da acceso a las de otros."""
    if user.is_staff:
        return queryset
    persona = persona_de(user)
    if persona is None:
        return queryset.none()
    return queryset.filter(persona=persona)


def filtrar_invitaciones(queryset, user):
    """Staff: todas. Persona: las que pidió y las de los terrenos que administra."""
    if user.is_staff:
        return queryset
    persona = persona_de(user)
    if persona is None:
        return queryset.none()
    return queryset.filter(Q(solicitante=persona) | Q(punto_acceso__terreno__administrador=persona))


def filtrar_registros_duracion(queryset, user):
    """Staff: todos. Persona: los de los terrenos que administra."""
    if user.is_staff:
        return queryset
    persona = persona_de(user)
    if persona is None:
        return queryset.none()
    return queryset.filter(terreno__administrador=persona)


def exigir_administracion_terreno(user, terreno):
    """Antes de guardar una vivienda o un punto: el terreno destino debe ser del solicitante."""
    if user.is_staff:
        return
    persona = persona_de(user)
    if persona is None or terreno.administrador_id != persona.pk:
        raise PermissionDenied('Solo el administrador de ese terreno puede registrar o mover datos en él.')


# ---------------------------------------------------------------- maestros

class PersonaPermission(BasePermission):
    """Staff: todo. Usuario normal: ve y edita solo su propia persona.

    Un operador también ve (solo GET) las personas vinculadas a los terrenos que opera:
    el mismo criterio que filtrar_personas, así el listado y el detalle coinciden.
    """

    def has_permission(self, request, view):
        if request.user.is_staff or view.action not in ('create', 'destroy'):
            return True
        self.message = 'Solo el personal (staff) puede crear o eliminar personas.'
        return False

    def has_object_permission(self, request, view, persona):
        if request.user.is_staff or persona.usuario_id == request.user.pk:
            return True
        if request.method in SAFE_METHODS:
            if filtrar_personas(type(persona).objects.filter(pk=persona.pk), request.user).exists():
                return True
            self.message = 'Solo puedes ver tu propia persona o las de los terrenos que operas.'
            return False
        self.message = 'Solo puedes editar tu propia persona.'
        return False


class TerrenoPermission(BasePermission):
    """Ver: administrador o residente. Editar: administrador. Crear o eliminar: staff.

    Cambiar el campo administrador también es solo del staff (TerrenoViewSet.perform_update).
    """

    def has_permission(self, request, view):
        if request.user.is_staff or view.action not in ('create', 'destroy'):
            return True
        self.message = 'Solo el personal (staff) puede crear o eliminar terrenos.'
        return False

    def has_object_permission(self, request, view, terreno):
        if request.user.is_staff:
            return True
        persona = persona_de(request.user)
        if persona is None:
            self.message = SIN_PERSONA
            return False
        if terreno.administrador_id == persona.pk:
            return True
        if request.method in SAFE_METHODS:
            if ParticipacionVivienda.objects.filter(persona=persona, activa=True, vivienda__terreno=terreno).exists():
                return True
            if opera(persona, terreno.pk):
                return True
            self.message = 'Este terreno está fuera de tu alcance.'
            return False
        self.message = SOLO_CONSULTA if opera(persona, terreno.pk) else (
            'Solo el administrador de este terreno puede modificarlo.')
        return False


class AlcanceTerrenoPermission(BasePermission):
    """Base para viviendas y puntos de acceso: los gestiona el administrador de su terreno."""

    def has_permission(self, request, view):
        if request.user.is_staff or request.method in SAFE_METHODS:
            return True
        persona = persona_de(request.user)
        if persona is None:
            self.message = SIN_PERSONA
            return False
        if view.action == 'create' and not persona.terrenos_administrados.exists():
            self.message = 'Solo el administrador de un terreno puede crear registros en él.'
            return False
        return True

    def has_object_permission(self, request, view, obj):
        if request.user.is_staff:
            return True
        persona = persona_de(request.user)
        if persona is not None and obj.terreno.administrador_id == persona.pk:
            return True
        operador = opera(persona, obj.terreno_id)
        if request.method in SAFE_METHODS:
            if operador or self.puede_ver(persona, obj):
                return True
            self.message = 'Este registro está fuera de tu alcance.'
            return False
        self.message = SOLO_CONSULTA if operador else 'Solo el administrador del terreno puede modificar este registro.'
        return False

    def puede_ver(self, persona, obj):
        return False


class ViviendaPermission(AlcanceTerrenoPermission):
    """Además del administrador del terreno, quienes participan en la vivienda pueden verla."""

    def puede_ver(self, persona, vivienda):
        return participa(persona, vivienda)


class PuntoAccesoPermission(AlcanceTerrenoPermission):
    """Solo el administrador del terreno ve y gestiona sus puntos de acceso."""


# ---------------------------------------------------------------- operación del negocio

class ParticipacionPermission(BasePermission):
    """Asignar una persona a una vivienda (POST /api/viviendas/{id}/participaciones/).

    - Staff: asigna cualquier rol en cualquier vivienda.
    - PROPIETARIO_ADMIN: solo el staff.
    - PROPIETARIO, ARRENDATARIO o CONVIVIENTE: el staff o quien tiene
      participación activa PROPIETARIO_ADMIN en ESA vivienda.
    - El administrador del terreno no gestiona a las personas de las viviendas.
    - Ver las participaciones: staff o quienes participan en la vivienda.

    La regla se evalúa sobre el rol pedido antes de validar y guardar: un
    rechazo no modifica la BD.
    """

    def has_object_permission(self, request, view, vivienda):
        user = request.user
        persona = persona_de(user)
        if request.method in SAFE_METHODS:
            if user.is_staff or participa(persona, vivienda):
                return True
            self.message = 'Solo quienes participan en esta vivienda pueden ver sus participaciones.'
            return False

        if user.is_staff:
            return True
        datos = request.data if hasattr(request.data, 'get') else {}
        rol = datos.get('rol')
        if rol == PROPIETARIO_ADMIN:
            self.message = 'Solo el personal (staff) puede asignar el rol PROPIETARIO_ADMIN.'
            return False
        es_propietario_admin = participa(persona, vivienda, PROPIETARIO_ADMIN)
        if rol in ParticipacionVivienda.Rol.values:
            self.message = 'Solo el staff o un propietario administrador activo de esta vivienda puede asignar este rol.'
            return es_propietario_admin
        # Rol ausente o inválido: si podría asignar, la validación explica el error con un 400.
        self.message = 'No tienes autoridad para asignar personas en esta vivienda.'
        return es_propietario_admin


# ---------------------------------------------------------------- control de accesos

SIN_PERSONA_INTENTOS = 'Tu cuenta no está vinculada a una persona: no puede registrar intentos de acceso.'


class CuentaConPersonaPermission(BasePermission):
    """POST /api/accesos/movil/: el intento se guarda a nombre de la persona de la cuenta.

    Una cuenta sin persona (también un staff sin persona) recibe 403. Quién puede
    abrir qué lo decide accesos.reglas.decidir_acceso, no este permiso.
    """
    message = SIN_PERSONA_INTENTOS

    def has_permission(self, request, view):
        return persona_de(request.user) is not None


class IntentoAccesoPermission(BasePermission):
    """Intentos de acceso: registrar (POST) y consultar el historial (GET).

    - Registrar (alias de POST /api/accesos/movil/): igual que
      CuentaConPersonaPermission, una cuenta sin persona recibe 403.
    - Ver un intento: staff, la persona del intento o el administrador u operador
      activo del terreno del punto. Fuera de eso, 403 (el listado usa filtrar_intentos).
    - Nadie edita ni elimina intentos: el ViewSet no tiene esas acciones (405).
    """

    def has_permission(self, request, view):
        if view.action != 'create' or persona_de(request.user) is not None:
            return True
        self.message = SIN_PERSONA_INTENTOS
        return False

    def has_object_permission(self, request, view, intento):
        if request.user.is_staff:
            return True
        persona = persona_de(request.user)
        if persona is not None and persona.pk in (intento.persona_id, intento.punto_acceso.terreno.administrador_id):
            return True
        if opera(persona, intento.punto_acceso.terreno_id):
            return True
        if persona is not None and intento.solicitante_id == persona.pk:
            return True
        self.message = 'Este intento de acceso está fuera de tu alcance.'
        return False


# ---------------------------------------------------------------- consultas de solo lectura

class AlcanceLecturaPermission(BasePermission):
    """Detalle de las consultas de solo lectura (trabajadores, autorizaciones y credenciales).

    Un registro es visible si el mismo filtro del listado lo incluiría, así el
    listado y el detalle no pueden contradecirse. Fuera de eso, 403. Las vistas
    no tienen POST, PUT, PATCH ni DELETE (405).
    """
    message = 'Este registro está fuera de tu alcance.'
    filtro = None  # Una de las funciones filtrar_* de este módulo.

    def has_object_permission(self, request, view, obj):
        return type(self).filtro(type(obj).objects.filter(pk=obj.pk), request.user).exists()


class TrabajadorTerrenoPermission(AlcanceLecturaPermission):
    filtro = filtrar_trabajadores


class AutorizacionAccesoPermission(AlcanceLecturaPermission):
    filtro = filtrar_autorizaciones


class CredencialPermission(AlcanceLecturaPermission):
    filtro = filtrar_credenciales


# ---------------------------------------------------------------- invitaciones QR

class InvitacionPermission(BasePermission):
    """Detalle y acciones de una invitación (el listado usa filtrar_invitaciones).

    - Ver (retrieve): staff, el solicitante o el administrador del terreno del punto.
    - Descargar el QR y revocar: solo el solicitante o el administrador del terreno, que son
      quienes pueden ver el código.
    - Cambiar la duración: solo el administrador del terreno.
    Fuera de eso, 403: conocer el id no da acceso. Crear lo decide accesos.invitaciones.
    """

    def has_object_permission(self, request, view, invitacion):
        persona = persona_de(request.user)
        es_admin = persona is not None and invitacion.punto_acceso.terreno.administrador_id == persona.pk
        es_solicitante = persona is not None and invitacion.solicitante_id == persona.pk
        if view.action == 'duracion':
            self.message = 'Solo el administrador del terreno puede cambiar la duración de una invitación.'
            return es_admin
        if view.action in ('qr', 'revocar'):
            self.message = 'Solo quien pidió la invitación o el administrador del terreno puede hacer esto.'
            return es_admin or es_solicitante
        self.message = 'Esta invitación está fuera de tu alcance.'
        return request.user.is_staff or es_admin or es_solicitante
