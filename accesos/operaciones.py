"""Operaciones de control de accesos: registrar un intento según el medio.

La regla de decisión vive en accesos/reglas.py (decidir_acceso). Aquí se valida
lo que envía el cliente, se arma el intento con lo que calcula el servidor y se
guarda. Un intento DENEGADO también se guarda: es parte del historial.
"""
from django.utils import timezone
from rest_framework.exceptions import NotFound, ValidationError
from .models import Credencial, IntentoAcceso, PuntoAcceso
from .reglas import decidir_acceso
from .serializers import SolicitudIntentoSerializer, SolicitudUidSerializer

# El móvil no informa proximidad real: la API deja constancia de que es simulada.
CONTEXTO_MOVIL = 'simulada'
# El lector no confirma que la puerta se haya abierto: la apertura también es simulada.
ESTADO_DISPOSITIVO = 'simulado'
# Campos del intento que calcula el servidor. Si el cliente los envía, el mensaje lo explica.
CAMPOS_DEL_SERVIDOR = (
    'persona', 'resultado', 'motivo', 'fecha_hora', 'medio',
    'credencial', 'uid_recibido', 'estado_dispositivo', 'contexto_proximidad',
)


def validar_campos(datos, permitidos, ejemplo, calculados_por_el_servidor=CAMPOS_DEL_SERVIDOR):
    """400 si el body no es un objeto JSON o trae campos distintos de `permitidos`.

    Si alguno de esos campos lo calcula el servidor (calculados_por_el_servidor), el mensaje lo dice.
    """
    if not isinstance(datos, dict):
        raise ValidationError({'detail': f'El body debe ser un objeto JSON, por ejemplo {ejemplo}.'})
    extra = [campo for campo in datos if campo not in permitidos]
    if not extra:
        return
    calculados = [campo for campo in extra if campo in calculados_por_el_servidor]
    otros = [campo for campo in extra if campo not in calculados_por_el_servidor]
    partes = []
    if calculados:
        partes.append(f'Estos campos los calcula el servidor: {", ".join(calculados)}.')
    if otros:
        partes.append(f'Campos no permitidos: {", ".join(otros)}.')
    solo = ' y '.join(f'"{campo}"' for campo in permitidos)
    raise ValidationError({'detail': ' '.join(partes) + f' Envía solo {solo}.'})


def registrar_acceso_movil(persona, datos):
    """POST /api/accesos/movil/ (y su alias POST /api/intentos-acceso/).

    El cliente envía solo {"acceso": <id del punto>}. La persona es la de la cuenta
    (la vista ya exigió JWT y una persona vinculada: 401 y 403). Orden de las demás
    respuestas: 400 (body inválido o con otros campos), 404 (punto inexistente) y,
    solo entonces, se decide y se guarda con medio=movil y contexto_proximidad
    "simulada". Devuelve el intento creado.
    """
    validar_campos(datos, ('acceso',), '{"acceso": 1}')
    solicitud = SolicitudIntentoSerializer(data=datos)
    solicitud.is_valid(raise_exception=True)
    punto = PuntoAcceso.objects.filter(pk=solicitud.validated_data['acceso']).first()
    if punto is None:
        raise NotFound('El punto de acceso no existe.')
    ahora = timezone.now()
    resultado, motivo = decidir_acceso(persona, punto, ahora)
    return IntentoAcceso.objects.create(
        persona=persona, punto_acceso=punto, medio=IntentoAcceso.Medio.MOVIL, fecha_hora=ahora,
        resultado=resultado, motivo=motivo, contexto_proximidad=CONTEXTO_MOVIL,
    )


def decidir_por_credencial(credencial, punto, ahora):
    """Resultado y motivo de un intento por uid, antes de las reglas de la persona.

    1. uid sin credencial                     -> DENEGADO, CREDENCIAL_DESCONOCIDA (sin persona)
    2. credencial BLOQUEADA o REVOCADA        -> DENEGADO, CREDENCIAL_INACTIVA (con su titular)
    3. credencial ACTIVA                      -> decidir_acceso(titular, punto, ahora)
    """
    Resultado, Motivo = IntentoAcceso.Resultado, IntentoAcceso.Motivo
    if credencial is None:
        return Resultado.DENEGADO, Motivo.CREDENCIAL_DESCONOCIDA
    if credencial.estado != Credencial.Estado.ACTIVA:
        return Resultado.DENEGADO, Motivo.CREDENCIAL_INACTIVA
    return decidir_acceso(credencial.persona, punto, ahora)


def registrar_acceso_uid(dispositivo, datos):
    """POST /api/accesos/uid/ con {"uid": "<uid leído>"} desde un lector autenticado.

    El punto es el del dispositivo. El body puede repetir "acceso", pero debe ser ese
    mismo punto (si no, 400). Cualquier otro campo, un uid vacío o demasiado largo y un
    body que no es objeto también responden 400 sin guardar nada. Un uid desconocido o
    una credencial inactiva no son errores: se registran como DENEGADO (201).
    Guarda medio=uid, la credencial, su titular (o null), uid_recibido y
    estado_dispositivo="simulado". Devuelve el intento creado.
    """
    validar_campos(datos, ('uid', 'acceso'), '{"uid": "RFID-0002"}')
    solicitud = SolicitudUidSerializer(data=datos)
    solicitud.is_valid(raise_exception=True)
    punto = dispositivo.punto_acceso
    acceso = solicitud.validated_data.get('acceso')
    if acceso is not None and acceso != punto.pk:
        raise ValidationError({'acceso': (
            f'No corresponde al punto de este dispositivo ({punto.nombre}, id {punto.pk}). '
            'Puedes omitir "acceso": el punto es el del dispositivo.'
        )})
    uid = solicitud.validated_data['uid']
    credencial = Credencial.objects.select_related('persona').filter(uid=uid).first()
    ahora = timezone.now()
    resultado, motivo = decidir_por_credencial(credencial, punto, ahora)
    return IntentoAcceso.objects.create(
        persona=credencial.persona if credencial else None, punto_acceso=punto, medio=IntentoAcceso.Medio.UID,
        fecha_hora=ahora, resultado=resultado, motivo=motivo, credencial=credencial, uid_recibido=uid,
        estado_dispositivo=ESTADO_DISPOSITIVO,
    )
