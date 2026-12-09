from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from rest_framework.viewsets import ModelViewSet, ReadOnlyModelViewSet
from config.filtros import entero_param, texto_param
from config.mixins import EliminacionProtegidaMixin
from config.permissions import (
    TerrenoPermission, TrabajadorTerrenoPermission, filtrar_terrenos, filtrar_trabajadores,
)
from .models import Terreno, TrabajadorTerreno
from .serializers import TerrenoSerializer, TrabajadorTerrenoSerializer

class TerrenoViewSet(EliminacionProtegidaMixin, ModelViewSet):
    queryset = Terreno.objects.select_related('administrador').order_by('id')
    serializer_class = TerrenoSerializer
    permission_classes = [IsAuthenticated, TerrenoPermission]
    campos_orden = {'nombre': 'nombre', 'codigo': 'codigo', 'id': 'id'}
    orden_predeterminado = 'nombre'
    mensaje_protegido = (
        'Este terreno tiene viviendas, puntos de acceso, trabajadores, operadores o registros de duración. '
        'Elimínalos antes de eliminar el terreno.'
    )

    def get_queryset(self):
        # Solo se filtra el listado. En detalle se busca entre todos para responder 403, no 404.
        queryset = super().get_queryset()
        if self.action != 'list':
            return queryset
        # Primero el alcance y después los filtros: un filtro nunca amplía lo visible.
        queryset = filtrar_terrenos(queryset, self.request.user)
        params, errores = self.request.query_params, {}
        codigo = texto_param(params, 'codigo', errores)
        nombre = texto_param(params, 'nombre', errores)
        administrador = entero_param(params, 'administrador', errores)
        if errores:
            raise ValidationError(errores)
        if codigo is not None:
            queryset = queryset.filter(codigo=codigo)
        if nombre is not None:
            queryset = queryset.filter(nombre__icontains=nombre)
        if administrador is not None:
            queryset = queryset.filter(administrador_id=administrador)
        return queryset

    def perform_update(self, serializer):
        # El administrador edita nombre, código y dirección, pero no puede ceder el terreno:
        # cambiar quién lo administra es una decisión del staff. Repetir el actual se permite.
        nuevo = serializer.validated_data.get('administrador')
        if (not self.request.user.is_staff and nuevo is not None
                and nuevo.pk != serializer.instance.administrador_id):
            raise PermissionDenied('Solo el personal (staff) puede cambiar el administrador de un terreno.')
        serializer.save()

    @action(detail=True, methods=['patch'], url_path='duracion-invitaciones')
    def duracion_invitaciones(self, request, pk=None):
        """PATCH {"duracion_minutos": 45}: duración de las invitaciones NUEVAS de este terreno.

        Solo el administrador del terreno o el staff (TerrenoPermission: 403 a los demás). Las
        invitaciones ya emitidas no cambian. Deja un RegistroDuracion con el valor anterior y el nuevo.
        """
        from accesos.invitaciones import cambiar_duracion_terreno
        from accesos.serializers import RegistroDuracionSerializer
        terreno = self.get_object()
        registro = cambiar_duracion_terreno(terreno, request.user, request.data)
        return Response({
            **self.get_serializer(terreno).data,
            'registro': RegistroDuracionSerializer(registro).data if registro else None,
        })


class TrabajadorTerrenoViewSet(ReadOnlyModelViewSet):
    """Consulta de trabajadores (solo lectura): los propios y los de los terrenos que administra.

    Filtros: ?terreno=<id> y ?persona=<id>, aplicados después del alcance.
    """
    queryset = TrabajadorTerreno.objects.select_related('persona', 'terreno').order_by('id')
    serializer_class = TrabajadorTerrenoSerializer
    permission_classes = [IsAuthenticated, TrabajadorTerrenoPermission]
    campos_orden = {'funcion': 'funcion', 'persona': 'persona_id', 'id': 'id'}
    orden_predeterminado = 'id'

    def get_queryset(self):
        queryset = super().get_queryset()
        if self.action != 'list':
            # En detalle se busca entre todos para responder 403, no 404.
            return queryset
        queryset = filtrar_trabajadores(queryset, self.request.user)
        errores = {}
        terreno = entero_param(self.request.query_params, 'terreno', errores)
        persona = entero_param(self.request.query_params, 'persona', errores)
        if errores:
            raise ValidationError(errores)
        if terreno is not None:
            queryset = queryset.filter(terreno_id=terreno)
        if persona is not None:
            queryset = queryset.filter(persona_id=persona)
        return queryset
