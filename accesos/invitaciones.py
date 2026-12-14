"""Invitaciones con QR: quién puede invitar, emisión, revocación, duración y canje.

Reglas:
- Invita el administrador del terreno del punto, o un PROPIETARIO_ADMIN activo de una
  vivienda de ese terreno que tenga una autorización vigente para ese mismo punto (solo
  invita a donde él mismo puede entrar).
- La duración de una invitación nueva es Terreno.duracion_invitacion_minutos; vence_en es
  emitida_en + duración. VENCIDA no se guarda: es una VIGENTE cuyo vence_en ya pasó.
- Una invitación sirve una sola vez. El canje la consume con un UPDATE condicional dentro
  de la misma transacción que registra el intento: de dos canjes simultáneos, solo uno
  puede cambiar la fila de VIGENTE a UTILIZADA.
- El código nunca se guarda en el historial ni se imprime.
"""
import io
import qrcode
from django.db import transaction
from django.utils import timezone
from rest_framework import serializers
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from config.mixins import Conflicto
from viviendas.models import ParticipacionVivienda
from .models import AutorizacionAcceso, IntentoAcceso, Invitacion, PuntoAcceso, RegistroDuracion
from .operaciones import validar_campos
from .reglas import autorizacion_vigente

Estado = Invitacion.Estado
Resultado = IntentoAcceso.Resultado
Motivo = IntentoAcceso.Motivo
MAX_ID = 2147483647
# Campos de una invitación que decide el servidor: si el cliente los envía, 400.
CALCULADOS_INVITACION = (
    'duracion_minutos', 'vence_en', 'codigo', 'codigo_qr', 'estado', 'estado_efectivo', 'solicitante',
    'emitida_en', 'utilizada_en', 'revocada_en', 'revocada_por', 'link_qr', 'id',
)


# ---------------------------------------------------------------- quién puede

def es_administrador(persona, terreno_id):
    from terrenos.models import Terreno
    return persona is not None and Terreno.objects.filter(pk=terreno_id, administrador=persona).exists()


def puede_invitar(persona, punto, ahora):
    """Administrador del terreno, o PROPIETARIO_ADMIN activo en ese terreno con autorización vigente en el punto."""
    if persona is None:
        return False
    if punto.terreno.administrador_id == persona.pk:
        return True
    es_propietario_admin = ParticipacionVivienda.objects.filter(
        persona=persona, activa=True, rol=ParticipacionVivienda.Rol.PROPIETARIO_ADMIN, vivienda__terreno=punto.terreno_id,
    ).exists()
    if not es_propietario_admin:
        return False
    autorizacion = AutorizacionAcceso.objects.filter(persona=persona, punto_acceso=punto).first()
    return autorizacion is not None and autorizacion_vigente(autorizacion, ahora)


# ---------------------------------------------------------------- emisión

class SolicitudInvitacionSerializer(serializers.Serializer):
    nombre_invitado = serializers.CharField(min_length=3, max_length=100)
    acceso = serializers.IntegerField(max_value=MAX_ID)


def crear_invitacion(persona, datos):
    """POST /api/invitaciones/. Orden: 400 (body), 404 (punto), 403 (sin derecho a invitar), 201."""
    validar_campos(datos, ('nombre_invitado', 'acceso'), '{"nombre_invitado": "Juan Perez", "acceso": 1}',
                   CALCULADOS_INVITACION)
    solicitud = SolicitudInvitacionSerializer(data=datos)
    solicitud.is_valid(raise_exception=True)
    punto = PuntoAcceso.objects.select_related('terreno').filter(pk=solicitud.validated_data['acceso']).first()
    if punto is None:
        raise NotFound('El punto de acceso no existe.')
    ahora = timezone.now()
    if not puede_invitar(persona, punto, ahora):
        raise PermissionDenied(
            'Solo invita el administrador del terreno o un PROPIETARIO_ADMIN activo de una vivienda del terreno '
            'con autorización vigente en ese acceso.'
        )
    return Invitacion.objects.create(
        solicitante=persona, nombre_invitado=solicitud.validated_data['nombre_invitado'], punto_acceso=punto,
        emitida_en=ahora, duracion_minutos=punto.terreno.duracion_invitacion_minutos,
    )


def imagen_qr(invitacion):
    """PNG cuyo contenido es el código de la invitación."""
    imagen = qrcode.make(invitacion.codigo)
    salida = io.BytesIO()
    imagen.save(salida, format='PNG')
    return salida.getvalue()


# ---------------------------------------------------------------- revocación y duración

MENSAJES_NO_VIGENTE = {
    Estado.UTILIZADA: 'La invitación ya fue utilizada.',
    Estado.REVOCADA: 'La invitación ya fue revocada.',
    Invitacion.VENCIDA: 'La invitación ya venció.',
}


def exigir_vigente(invitacion, ahora, accion):
    estado = invitacion.estado_efectivo(ahora)
    if estado != Estado.VIGENTE:
        raise Conflicto(f'{MENSAJES_NO_VIGENTE[estado]} No se puede {accion}: una invitación nunca se reactiva.')


def revocar_invitacion(invitacion, usuario):
    """409 si ya está utilizada, revocada o vencida. El UPDATE condicional evita revocar una que se acaba de canjear."""
    ahora = timezone.now()
    exigir_vigente(invitacion, ahora, 'revocar')
    cambiadas = Invitacion.objects.filter(pk=invitacion.pk, estado=Estado.VIGENTE, vence_en__gt=ahora).update(
        estado=Estado.REVOCADA, revocada_en=ahora, revocada_por=usuario,
    )
    invitacion.refresh_from_db()
    if cambiadas != 1:
        exigir_vigente(invitacion, ahora, 'revocar')
    return invitacion


class DuracionSerializer(serializers.Serializer):
    duracion_minutos = serializers.IntegerField(min_value=1, max_value=1440)

    def validate_duracion_minutos(self, valor):
        if isinstance(self.initial_data.get('duracion_minutos'), bool):
            raise serializers.ValidationError('Debe ser un número entero de minutos.')
        return valor


def leer_duracion(datos):
    validar_campos(datos, ('duracion_minutos',), '{"duracion_minutos": 60}')
    solicitud = DuracionSerializer(data=datos)
    solicitud.is_valid(raise_exception=True)
    return solicitud.validated_data['duracion_minutos']


@transaction.atomic
def ajustar_duracion(invitacion, usuario, datos):
    """PATCH /api/invitaciones/{id}/duracion/: 400 (valor), 409 (no vigente) y recálculo desde emitida_en.

    Conserva el código y emitida_en. Si la nueva duración deja vence_en en el pasado, la
    invitación queda vencida desde ese momento. Registra el cambio en RegistroDuracion.
    """
    minutos = leer_duracion(datos)
    ahora = timezone.now()
    exigir_vigente(invitacion, ahora, 'cambiar su duración')
    anterior = invitacion.duracion_minutos
    invitacion.duracion_minutos = minutos
    invitacion.calcular_vencimiento()
    cambiadas = Invitacion.objects.filter(pk=invitacion.pk, estado=Estado.VIGENTE, vence_en__gt=ahora).update(
        duracion_minutos=minutos, vence_en=invitacion.vence_en,
    )
    if cambiadas != 1:  # Se canjeó o revocó entre la lectura y el UPDATE.
        invitacion.refresh_from_db()
        exigir_vigente(invitacion, ahora, 'cambiar su duración')
    RegistroDuracion.objects.create(terreno_id=invitacion.punto_acceso.terreno_id, invitacion=invitacion,
                                    usuario=usuario, valor_anterior=anterior, valor_nuevo=minutos, fecha=ahora)
    invitacion.refresh_from_db()
    return invitacion


@transaction.atomic
def cambiar_duracion_terreno(terreno, usuario, datos):
    """PATCH /api/terrenos/{id}/duracion-invitaciones/: solo afecta a las invitaciones nuevas.

    Devuelve el RegistroDuracion creado, o None si el valor no cambió (no se audita un no-cambio).
    """
    minutos = leer_duracion(datos)
    anterior = terreno.duracion_invitacion_minutos
    if minutos == anterior:
        return None
    terreno.duracion_invitacion_minutos = minutos
    terreno.save(update_fields=['duracion_invitacion_minutos'])
    return RegistroDuracion.objects.create(terreno=terreno, usuario=usuario, valor_anterior=anterior,
                                           valor_nuevo=minutos)


# ---------------------------------------------------------------- canje

class SolicitudCanjeSerializer(serializers.Serializer):
    codigo_qr = serializers.CharField(max_length=100)
    acceso = serializers.IntegerField(max_value=MAX_ID)


def motivo_rechazo(invitacion, punto, ahora):
    """Por qué la invitación no sirve en este punto y momento, o None si sirve.

    Orden: revocada, utilizada, vencida, otro acceso y punto inactivo.
    """
    if invitacion.estado == Estado.REVOCADA:
        return Motivo.INVITACION_REVOCADA
    if invitacion.estado == Estado.UTILIZADA:
        return Motivo.INVITACION_UTILIZADA
    if invitacion.vence_en <= ahora:
        return Motivo.INVITACION_VENCIDA
    if invitacion.punto_acceso_id != punto.pk:
        return Motivo.ACCESO_INCORRECTO
    if not punto.activo:
        return Motivo.ACCESO_INACTIVO
    return None


def resolver_canje(invitacion, punto, ahora):
    """Decide el canje de una invitación ya leída (puede estar desactualizada) y la consume si corresponde.

    El consumo es un UPDATE condicional: solo cambia la fila si sigue VIGENTE, sin vencer y en
    ese punto. Si devuelve 1, este canje ganó (PERMITIDO). Si devuelve 0, otro la consumió o
    revocó entre la lectura y el UPDATE: se vuelve a leer y se responde con el motivo real.
    """
    if invitacion is None:
        return Resultado.DENEGADO, Motivo.CODIGO_DESCONOCIDO
    motivo = motivo_rechazo(invitacion, punto, ahora)
    if motivo is not None:
        return Resultado.DENEGADO, motivo
    consumidas = Invitacion.objects.filter(
        pk=invitacion.pk, estado=Estado.VIGENTE, vence_en__gt=ahora, punto_acceso=punto,
    ).update(estado=Estado.UTILIZADA, utilizada_en=ahora)
    invitacion.refresh_from_db()
    if consumidas == 1:
        return Resultado.PERMITIDO, Motivo.INVITACION_VIGENTE
    return Resultado.DENEGADO, motivo_rechazo(invitacion, punto, ahora) or Motivo.INVITACION_UTILIZADA


def registrar_canje(invitacion, punto, ahora):
    """Consume (si corresponde) y registra el intento en UNA transacción. Nunca guarda el código."""
    with transaction.atomic():
        resultado, motivo = resolver_canje(invitacion, punto, ahora)
        return IntentoAcceso.objects.create(
            punto_acceso=punto, persona=None, medio=IntentoAcceso.Medio.QR, fecha_hora=ahora,
            resultado=resultado, motivo=motivo, invitacion=invitacion,
            invitado_nombre=invitacion.nombre_invitado if invitacion else None,
            solicitante=invitacion.solicitante if invitacion else None,
        )


def canjear_invitacion(datos):
    """POST /api/accesos/invitacion/ (público). 400 (body), 404 (punto) o 201 con el intento registrado."""
    validar_campos(datos, ('codigo_qr', 'acceso'), '{"codigo_qr": "...", "acceso": 1}', ())
    solicitud = SolicitudCanjeSerializer(data=datos)
    solicitud.is_valid(raise_exception=True)
    punto = PuntoAcceso.objects.filter(pk=solicitud.validated_data['acceso']).first()
    if punto is None:
        raise NotFound('El punto de acceso no existe.')
    invitacion = Invitacion.objects.select_related('solicitante').filter(
        codigo=solicitud.validated_data['codigo_qr']).first()
    return registrar_canje(invitacion, punto, timezone.now())


def respuesta_canje(intento):
    """PERMITIDO: datos del invitado y del acceso. DENEGADO: solo el resultado, sin datos personales."""
    datos = {
        'intento_id': intento.pk, 'resultado': intento.resultado, 'motivo': intento.motivo,
        'motivo_descripcion': intento.get_motivo_display(),
    }
    if intento.resultado == Resultado.PERMITIDO:
        datos.update({
            'persona': {'nombre': intento.invitado_nombre, 'tipo': 'invitado'},
            'acceso': {'id': intento.punto_acceso_id, 'nombre': intento.punto_acceso.nombre},
            'invitacion_estado': intento.invitacion.estado,
        })
    return datos
