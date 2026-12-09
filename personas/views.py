from django.db.models import Exists, OuterRef, Q
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.viewsets import ModelViewSet
from accesos.models import Credencial, IntentoAcceso, Invitacion
from config.filtros import booleano_param, texto_param
from config.mixins import Conflicto, EliminacionProtegidaMixin, protegido_por
from config.permissions import PersonaPermission, filtrar_personas
from viviendas.models import ParticipacionVivienda
from .models import Persona
from .serializers import PersonaSerializer

class PersonaViewSet(EliminacionProtegidaMixin, ModelViewSet):
    queryset = Persona.objects.order_by('id')
    serializer_class = PersonaSerializer
    permission_classes = [IsAuthenticated, PersonaPermission]
    # Paginación (PaginacionEstandar) y orden (OrdenamientoFilter) vienen de config/settings.py.
    campos_orden = {'apellidos': 'apellidos', 'nombres': 'nombres', 'codigo': 'codigo', 'id': 'id'}
    orden_predeterminado = 'apellidos'
    # PROTECT impide dejar un terreno sin administrador y perder el historial de accesos.
    mensaje_protegido = 'Esta persona administra terrenos. Reasigna sus terrenos antes de eliminarla.'

    def get_queryset(self):
        # Solo se filtra el listado. En detalle se busca entre todos para responder 403, no 404.
        queryset = super().get_queryset()
        if self.action != 'list':
            return queryset
        # Primero el alcance y después los filtros: un filtro nunca amplía lo visible.
        queryset = filtrar_personas(queryset, self.request.user)
        params, errores = self.request.query_params, {}
        codigo = texto_param(params, 'codigo', errores)
        email = texto_param(params, 'email', errores, largo_maximo=254)
        nombre = texto_param(params, 'nombre', errores)
        con_cuenta = booleano_param(params, 'con_cuenta', errores)
        if errores:
            raise ValidationError(errores)
        if codigo is not None:
            queryset = queryset.filter(codigo=codigo)
        if email is not None:
            queryset = queryset.filter(email__iexact=email)
        if nombre is not None:
            queryset = queryset.filter(Q(nombres__icontains=nombre) | Q(apellidos__icontains=nombre))
        if con_cuenta is not None:
            queryset = queryset.filter(usuario__isnull=not con_cuenta)
        return queryset

    def mensaje_proteccion(self, error):
        if protegido_por(error, IntentoAcceso):
            return ('Esta persona tiene intentos de acceso en el historial, que no se borran. '
                    'No se puede eliminar.')
        if protegido_por(error, Invitacion):
            return 'Esta persona emitió invitaciones, que se conservan con el historial. No se puede eliminar.'
        if protegido_por(error, Credencial):
            return ('Esta persona tiene credenciales registradas. Elimínalas o reasígnalas antes de '
                    'eliminar a la persona.')
        return self.mensaje_protegido

    def perform_destroy(self, persona):
        # Las participaciones se borran en CASCADE con la persona, pero ninguna vivienda debe
        # quedar sin propietario administrador activo: solo él (o el staff) gestiona a sus personas.
        PA = ParticipacionVivienda.Rol.PROPIETARIO_ADMIN
        otro_admin = ParticipacionVivienda.objects.filter(
            vivienda=OuterRef('vivienda'), rol=PA, activa=True,
        ).exclude(persona=persona)
        unicas = persona.participaciones.filter(rol=PA, activa=True).filter(~Exists(otro_admin))
        viviendas = [str(p.vivienda) for p in unicas.select_related('vivienda__terreno')]
        if viviendas:
            raise Conflicto(
                'Esta persona es el único PROPIETARIO_ADMIN activo de: ' + ', '.join(viviendas)
                + '. Asigna otro propietario administrador antes de eliminarla.'
            )
        super().perform_destroy(persona)
