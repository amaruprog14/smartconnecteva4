from django.utils import timezone
from rest_framework import status
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.mixins import ListModelMixin, RetrieveModelMixin
from django.http import HttpResponse
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny
from rest_framework.renderers import BaseRenderer, JSONRenderer
from rest_framework.settings import api_settings
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView
from rest_framework.viewsets import GenericViewSet, ModelViewSet, ReadOnlyModelViewSet
from config.filtros import booleano_param, entero_param, opcion_param, texto_param
from config.mixins import EliminacionProtegidaMixin, protegido_por
from config.permissions import (
    AutorizacionAccesoPermission, CredencialPermission, CuentaConPersonaPermission, IntentoAccesoPermission,
    PuntoAccesoPermission, exigir_administracion_terreno, filtrar_autorizaciones, filtrar_credenciales,
    InvitacionPermission, filtrar_intentos, filtrar_invitaciones, filtrar_puntos_acceso, filtrar_registros_duracion,
    persona_de,
)
from .historial import filtrar_historial
from .invitaciones import (
    ajustar_duracion, canjear_invitacion, crear_invitacion, imagen_qr, respuesta_canje, revocar_invitacion,
)
from .models import (
    AutorizacionAcceso, Credencial, Dispositivo, IntentoAcceso, Invitacion, PuntoAcceso, RegistroDuracion,
)
from .autenticacion import DispositivoAuthentication, DispositivoAutenticadoPermission
from .operaciones import registrar_acceso_movil, registrar_acceso_uid
from .serializers import (
    AutorizacionAccesoSerializer, CredencialSerializer, IntentoAccesoSerializer, InvitacionSerializer,
    PuntoAccesoSerializer, RegistroDuracionSerializer,
)

class PuntoAccesoViewSet(EliminacionProtegidaMixin, ModelViewSet):
    queryset = PuntoAcceso.objects.select_related('terreno').order_by('id')
    serializer_class = PuntoAccesoSerializer
    permission_classes = [IsAuthenticated, PuntoAccesoPermission]
    campos_orden = {'nombre': 'nombre', 'tipo': 'tipo', 'terreno': 'terreno_id', 'id': 'id'}
    orden_predeterminado = 'nombre'
    # PROTECT desde IntentoAcceso: el historial no se pierde al borrar el punto.
    mensaje_protegido = (
        'Este punto de acceso tiene intentos registrados en el historial, que no se borran. '
        'Desactívalo (activo=false) en vez de eliminarlo.'
    )

    def mensaje_proteccion(self, error):
        if protegido_por(error, Invitacion):
            return 'Este punto de acceso tiene invitaciones, que se conservan. Desactívalo (activo=false) en vez de eliminarlo.'
        if protegido_por(error, Dispositivo):
            return 'Este punto de acceso tiene lectores instalados. Elimínalos o muévelos antes de eliminarlo.'
        return self.mensaje_protegido

    def get_queryset(self):
        # Solo se filtra el listado. En detalle se busca entre todos para responder 403, no 404.
        queryset = super().get_queryset()
        if self.action != 'list':
            return queryset
        # Primero el alcance y después los filtros: un filtro nunca amplía lo visible.
        queryset = filtrar_puntos_acceso(queryset, self.request.user)
        params, errores = self.request.query_params, {}
        terreno = entero_param(params, 'terreno', errores)
        vivienda = entero_param(params, 'vivienda', errores)
        comun = booleano_param(params, 'comun', errores)
        tipo = opcion_param(params, 'tipo', PuntoAcceso.Tipo.values, errores)
        activo = booleano_param(params, 'activo', errores)
        nombre = texto_param(params, 'nombre', errores)
        if errores:
            raise ValidationError(errores)
        if terreno is not None:
            queryset = queryset.filter(terreno_id=terreno)
        if vivienda is not None:
            queryset = queryset.filter(vivienda_id=vivienda)
        if comun is not None:
            # Un punto común no tiene vivienda.
            queryset = queryset.filter(vivienda__isnull=comun)
        if tipo is not None:
            queryset = queryset.filter(tipo=tipo)
        if activo is not None:
            queryset = queryset.filter(activo=activo)
        if nombre is not None:
            queryset = queryset.filter(nombre__icontains=nombre)
        return queryset

    def perform_create(self, serializer):
        exigir_administracion_terreno(self.request.user, serializer.validated_data['terreno'])
        serializer.save()

    def perform_update(self, serializer):
        terreno = serializer.validated_data.get('terreno', serializer.instance.terreno)
        exigir_administracion_terreno(self.request.user, terreno)
        serializer.save()


class IntentoAccesoViewSet(ListModelMixin, RetrieveModelMixin, GenericViewSet):
    """Historial de intentos (GET) y alias del acceso por móvil (POST).

    GET lista (paginado, con filtros y ?ordering=; por defecto del más reciente al
    más antiguo) o muestra un intento. No hay PUT, PATCH ni DELETE: el historial
    solo crece (405).

    POST /api/intentos-acceso/ es un alias de la ruta oficial POST /api/accesos/movil/
    (AccesoMovilView): delega en el mismo código, registrar_acceso_movil().
    """
    queryset = IntentoAcceso.objects.select_related('persona', 'punto_acceso__terreno').order_by('-fecha_hora', '-id')
    serializer_class = IntentoAccesoSerializer
    permission_classes = [IsAuthenticated, IntentoAccesoPermission]
    campos_orden = {'fecha_hora': 'fecha_hora', 'resultado': 'resultado', 'medio': 'medio', 'id': 'id'}
    orden_predeterminado = '-fecha_hora'

    def get_queryset(self):
        queryset = super().get_queryset()
        if self.action != 'list':
            # En detalle se busca entre todos para responder 403, no 404, como en el resto del proyecto.
            return queryset
        # Primero el alcance y después los filtros: un filtro nunca amplía lo visible.
        queryset = filtrar_intentos(queryset, self.request.user)
        return filtrar_historial(queryset, self.request.query_params)

    def create(self, request, *args, **kwargs):
        # Alias: 401 y 403 (sin persona) ya se aplicaron con los permisos; el resto es igual a la ruta oficial.
        intento = registrar_acceso_movil(persona_de(request.user), request.data)
        return Response(self.get_serializer(intento).data, status=status.HTTP_201_CREATED)


class AccesoMovilView(APIView):
    """POST /api/accesos/movil/ con {"acceso": <id del punto>}: ruta oficial del acceso por móvil.

    - 401 sin JWT o con uno inválido (la autenticación es la global: JWT).
    - 403 si la cuenta no tiene persona vinculada: el intento se guarda a nombre de ella.
    - 400 si el body no es un objeto JSON, si acceso falta o no es entero, o si trae
      cualquier otro campo; 404 si el punto no existe. Ningún rechazo guarda nada.
    - 201 con el intento: el servidor decide con decidir_acceso() y guarda medio=movil
      y contexto_proximidad="simulada". Un DENEGADO también es 201.
    """
    permission_classes = [IsAuthenticated, CuentaConPersonaPermission]

    def post(self, request):
        intento = registrar_acceso_movil(persona_de(request.user), request.data)
        return Response(IntentoAccesoSerializer(intento).data, status=status.HTTP_201_CREATED)


class AccesoUidView(APIView):
    """POST /api/accesos/uid/ con {"uid": "RFID-0002"}: un lector informa el uid de una tarjeta o llavero.

    - 401 sin el header X-Dispositivo-Clave, con una clave inválida o con un dispositivo
      inactivo. Solo autentica DispositivoAuthentication: un JWT no sirve aquí.
    - 400 si el body es inválido, trae otros campos o trae un "acceso" distinto del punto
      del dispositivo.
    - 201 con el intento (también DENEGADO): uid desconocido, credencial inactiva o la
      regla de siempre con el titular (accesos.operaciones.registrar_acceso_uid).
    """
    authentication_classes = [DispositivoAuthentication]
    permission_classes = [DispositivoAutenticadoPermission]

    def post(self, request):
        intento = registrar_acceso_uid(request.auth, request.data)
        return Response(IntentoAccesoSerializer(intento).data, status=status.HTTP_201_CREATED)


class AutorizacionAccesoViewSet(ReadOnlyModelViewSet):
    """Consulta de autorizaciones (solo lectura): las propias y las de los puntos de los terrenos que administra.

    Filtros: ?persona=<id>, ?acceso=<id>, ?terreno=<id> y ?activa=true|false, después del alcance.
    vigente se calcula con accesos.reglas.autorizacion_vigente en el momento de la consulta.
    """
    queryset = AutorizacionAcceso.objects.select_related('persona', 'punto_acceso').order_by('id')
    serializer_class = AutorizacionAccesoSerializer
    permission_classes = [IsAuthenticated, AutorizacionAccesoPermission]
    campos_orden = {'persona': 'persona_id', 'punto_acceso': 'punto_acceso_id', 'id': 'id'}
    orden_predeterminado = 'id'

    def get_serializer_context(self):
        # Una sola hora para toda la respuesta: todas las filas se evalúan en el mismo instante.
        return {**super().get_serializer_context(), 'ahora': timezone.now()}

    def get_queryset(self):
        queryset = super().get_queryset()
        if self.action != 'list':
            return queryset
        queryset = filtrar_autorizaciones(queryset, self.request.user)
        params, errores = self.request.query_params, {}
        persona = entero_param(params, 'persona', errores)
        acceso = entero_param(params, 'acceso', errores)
        terreno = entero_param(params, 'terreno', errores)
        activa = booleano_param(params, 'activa', errores)
        if errores:
            raise ValidationError(errores)
        if persona is not None:
            queryset = queryset.filter(persona_id=persona)
        if acceso is not None:
            queryset = queryset.filter(punto_acceso_id=acceso)
        if terreno is not None:
            queryset = queryset.filter(punto_acceso__terreno_id=terreno)
        if activa is not None:
            queryset = queryset.filter(activa=activa)
        return queryset


class CredencialViewSet(ReadOnlyModelViewSet):
    """Consulta de credenciales (solo lectura): solo las propias; el staff ve todas.

    Administrar un terreno no da acceso a las credenciales de otras personas. Filtro: ?estado=.
    """
    queryset = Credencial.objects.select_related('persona').order_by('id')
    serializer_class = CredencialSerializer
    permission_classes = [IsAuthenticated, CredencialPermission]
    campos_orden = {'uid': 'uid', 'estado': 'estado', 'id': 'id'}
    orden_predeterminado = 'uid'

    def get_queryset(self):
        queryset = super().get_queryset()
        if self.action != 'list':
            return queryset
        queryset = filtrar_credenciales(queryset, self.request.user)
        errores = {}
        estado = opcion_param(self.request.query_params, 'estado', Credencial.Estado.values, errores)
        if errores:
            raise ValidationError(errores)
        if estado is not None:
            queryset = queryset.filter(estado=estado)
        return queryset


# ---------------------------------------------------------------- invitaciones QR

ESTADOS_INVITACION = ['VIGENTE', 'UTILIZADA', 'REVOCADA', 'VENCIDA']


class PNGRenderer(BaseRenderer):
    """Permite pedir el QR con Accept: image/png (la vista devuelve los bytes de la imagen)."""
    media_type = 'image/png'
    format = 'png'
    charset = None
    render_style = 'binary'

    def render(self, data, accepted_media_type=None, renderer_context=None):
        return data


class InvitacionViewSet(ListModelMixin, RetrieveModelMixin, GenericViewSet):
    """Invitaciones con QR (JWT). Reglas en accesos/invitaciones.py.

    - POST crea (administrador del terreno o PROPIETARIO_ADMIN autorizado en el punto).
    - GET lista y detalle: el solicitante ve las suyas y el administrador las de su terreno
      (staff: todas). Filtros ?estado= (VIGENTE, UTILIZADA, REVOCADA o VENCIDA) y ?acceso=.
    - GET {id}/qr/ (PNG), POST {id}/revocar/ y PATCH {id}/duracion/ (solo el administrador).
    """
    queryset = Invitacion.objects.select_related('solicitante', 'punto_acceso__terreno')
    serializer_class = InvitacionSerializer
    permission_classes = [IsAuthenticated, InvitacionPermission]
    campos_orden = {'emitida_en': 'emitida_en', 'vence_en': 'vence_en', 'estado': 'estado', 'id': 'id'}
    orden_predeterminado = '-emitida_en'

    def get_serializer_context(self):
        return {**super().get_serializer_context(), 'ahora': timezone.now(), 'persona': persona_de(self.request.user)}

    def get_queryset(self):
        queryset = super().get_queryset()
        if self.action != 'list':
            return queryset  # En detalle se busca entre todas para responder 403, no 404.
        queryset = filtrar_invitaciones(queryset, self.request.user)
        params, errores = self.request.query_params, {}
        estado = opcion_param(params, 'estado', ESTADOS_INVITACION, errores)
        acceso = entero_param(params, 'acceso', errores)
        if errores:
            raise ValidationError(errores)
        ahora = timezone.now()
        if estado == 'VENCIDA':
            queryset = queryset.filter(estado=Invitacion.Estado.VIGENTE, vence_en__lte=ahora)
        elif estado == 'VIGENTE':
            queryset = queryset.filter(estado=estado, vence_en__gt=ahora)
        elif estado is not None:
            queryset = queryset.filter(estado=estado)
        if acceso is not None:
            queryset = queryset.filter(punto_acceso_id=acceso)
        return queryset

    def create(self, request, *args, **kwargs):
        invitacion = crear_invitacion(persona_de(request.user), request.data)
        return Response(self.get_serializer(invitacion).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=['get'], renderer_classes=[JSONRenderer, PNGRenderer])
    def qr(self, request, pk=None):
        invitacion = self.get_object()
        respuesta = HttpResponse(imagen_qr(invitacion), content_type='image/png')
        respuesta['Cache-Control'] = 'no-store'  # Es un secreto: que no quede en cachés intermedias.
        return respuesta

    @action(detail=True, methods=['post'])
    def revocar(self, request, pk=None):
        invitacion = revocar_invitacion(self.get_object(), request.user)
        return Response(self.get_serializer(invitacion).data)

    @action(detail=True, methods=['patch'])
    def duracion(self, request, pk=None):
        invitacion = ajustar_duracion(self.get_object(), request.user, request.data)
        return Response(self.get_serializer(invitacion).data)


class RegistroDuracionViewSet(ListModelMixin, GenericViewSet):
    """Auditoría de duraciones (solo lectura): el administrador ve los de sus terrenos y el staff todos.

    Filtros ?terreno= e ?invitacion=. Orden por fecha o id (predeterminado -fecha).
    """
    queryset = RegistroDuracion.objects.select_related('terreno', 'usuario')
    serializer_class = RegistroDuracionSerializer
    campos_orden = {'fecha': 'fecha', 'id': 'id'}
    orden_predeterminado = '-fecha'

    def get_queryset(self):
        queryset = filtrar_registros_duracion(super().get_queryset(), self.request.user)
        params, errores = self.request.query_params, {}
        terreno = entero_param(params, 'terreno', errores)
        invitacion = entero_param(params, 'invitacion', errores)
        if errores:
            raise ValidationError(errores)
        if terreno is not None:
            queryset = queryset.filter(terreno_id=terreno)
        if invitacion is not None:
            queryset = queryset.filter(invitacion_id=invitacion)
        return queryset


class CanjeQRThrottle(ScopedRateThrottle):
    """ScopedRateThrottle que lee la tasa al momento (CANJE_QR_THROTTLE), no al importar la clase."""

    def get_rate(self):
        return api_settings.DEFAULT_THROTTLE_RATES[self.scope]


class CanjeInvitacionView(APIView):
    """POST /api/accesos/invitacion/ PÚBLICO con {"codigo_qr": "...", "acceso": <id>}.

    Sin autenticación: el invitado no tiene cuenta. Limitado por IP con el alcance canje_qr
    (429 al superarlo). 400 si el body es inválido, 404 si el punto no existe; si no, 201 con
    el intento registrado por accesos.invitaciones.canjear_invitacion.
    """
    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [CanjeQRThrottle]
    throttle_scope = 'canje_qr'

    def post(self, request):
        intento = canjear_invitacion(request.data)
        return Response(respuesta_canje(intento), status=status.HTTP_201_CREATED)
