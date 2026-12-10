from rest_framework import status
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.viewsets import ModelViewSet
from config.filtros import booleano_param, entero_param, opcion_param
from config.mixins import EliminacionProtegidaMixin
from config.permissions import (
    ParticipacionPermission, ViviendaPermission, exigir_administracion_terreno, filtrar_viviendas,
)
from config.ordenamiento import ordenar
from .models import ParticipacionVivienda, Vivienda
from .serializers import ParticipacionViviendaSerializer, ViviendaSerializer

CAMPOS_ORDEN_PARTICIPACIONES = {'rol': 'rol', 'persona': 'persona_id', 'id': 'id'}


def filtrar_participaciones(queryset, params):
    """Filtros de GET /api/viviendas/{id}/participaciones/: ?rol=, ?activa= y ?persona=.

    Se aplican sobre las participaciones de una vivienda que el usuario ya puede ver
    (ParticipacionPermission), así que no amplían el alcance.
    """
    errores = {}
    rol = opcion_param(params, 'rol', ParticipacionVivienda.Rol.values, errores)
    activa = booleano_param(params, 'activa', errores)
    persona = entero_param(params, 'persona', errores)
    if errores:
        raise ValidationError(errores)
    if rol is not None:
        queryset = queryset.filter(rol=rol)
    if activa is not None:
        queryset = queryset.filter(activa=activa)
    if persona is not None:
        queryset = queryset.filter(persona_id=persona)
    return queryset


class ViviendaViewSet(EliminacionProtegidaMixin, ModelViewSet):
    queryset = Vivienda.objects.select_related('terreno').order_by('id')
    serializer_class = ViviendaSerializer
    permission_classes = [IsAuthenticated, ViviendaPermission]
    campos_orden = {'identificador': 'identificador', 'terreno': 'terreno_id', 'id': 'id'}
    orden_predeterminado = 'identificador'
    mensaje_protegido = (
        'Esta vivienda tiene puntos de acceso o participaciones. Elimínalos antes de eliminar la vivienda.'
    )

    def get_queryset(self):
        # Solo se filtra el listado. En detalle se busca entre todos para responder 403, no 404.
        queryset = super().get_queryset()
        if self.action != 'list':
            return queryset
        queryset = filtrar_viviendas(queryset, self.request.user)
        # Filtros opcionales, aplicados sobre lo que el usuario ya puede ver:
        # ?terreno=<id> y ?identificador=<texto> (coincidencia exacta).
        errores = {}
        terreno = entero_param(self.request.query_params, 'terreno', errores)
        if errores:
            raise ValidationError(errores)
        if terreno is not None:
            queryset = queryset.filter(terreno_id=terreno)
        identificador = self.request.query_params.get('identificador')
        if identificador is not None:
            queryset = queryset.filter(identificador=identificador)
        return queryset

    def perform_create(self, serializer):
        exigir_administracion_terreno(self.request.user, serializer.validated_data['terreno'])
        serializer.save()

    def perform_update(self, serializer):
        terreno = serializer.validated_data.get('terreno', serializer.instance.terreno)
        exigir_administracion_terreno(self.request.user, terreno)
        serializer.save()

    @action(
        detail=True,
        methods=['get', 'post'],
        permission_classes=[IsAuthenticated, ParticipacionPermission],
        serializer_class=ParticipacionViviendaSerializer,
    )
    def participaciones(self, request, pk=None):
        """Operación del negocio: listar o asignar personas a esta vivienda.

        Orden de las reglas: get_object() aplica ParticipacionPermission (403 sin
        autoridad), luego el serializer valida datos y duplicados (400) y solo
        entonces se guarda. Ningún rechazo modifica la BD.
        """
        vivienda = self.get_object()
        if request.method == 'GET':
            # Mismo orden que un listado: alcance (get_object), filtros, orden y página.
            participaciones = filtrar_participaciones(vivienda.participaciones.select_related('persona'),
                                                      request.query_params)
            participaciones = ordenar(participaciones, request.query_params, CAMPOS_ORDEN_PARTICIPACIONES, 'id')
            # Es un @action: los filter backends y la paginación no se aplican solos, se llaman a mano.
            pagina = self.paginate_queryset(participaciones)
            return self.get_paginated_response(self.get_serializer(pagina, many=True).data)
        serializer = ParticipacionViviendaSerializer(
            data=request.data, context={**self.get_serializer_context(), 'vivienda': vivienda},
        )
        serializer.is_valid(raise_exception=True)
        serializer.save(vivienda=vivienda)
        return Response(serializer.data, status=status.HTTP_201_CREATED)
