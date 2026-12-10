from django.utils import timezone
from rest_framework import status
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.mixins import ListModelMixin, RetrieveModelMixin
from rest_framework.views import APIView
from rest_framework.viewsets import GenericViewSet, ModelViewSet, ReadOnlyModelViewSet
from config.filtros import booleano_param, entero_param, opcion_param, texto_param
from config.mixins import EliminacionProtegidaMixin
from config.permissions import (
    AutorizacionAccesoPermission, CredencialPermission, CuentaConPersonaPermission, IntentoAccesoPermission,
    PuntoAccesoPermission, exigir_administracion_terreno, filtrar_autorizaciones, filtrar_credenciales,
    filtrar_intentos, filtrar_puntos_acceso, persona_de,
)
from .historial import filtrar_historial
from .models import AutorizacionAcceso, Credencial, IntentoAcceso, PuntoAcceso
from .autenticacion import DispositivoAuthentication, DispositivoAutenticadoPermission
from .operaciones import registrar_acceso_movil, registrar_acceso_uid
from .serializers import (
    AutorizacionAccesoSerializer, CredencialSerializer, IntentoAccesoSerializer, PuntoAccesoSerializer,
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
