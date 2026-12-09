from django.contrib import admin
from django.urls import include, path
from rest_framework.routers import DefaultRouter
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView
from config.views import InfoView
from personas.views import PersonaViewSet
from terrenos.views import TerrenoViewSet, TrabajadorTerrenoViewSet
from viviendas.views import ViviendaViewSet
from accesos.views import (
    AccesoMovilView, AccesoUidView, AutorizacionAccesoViewSet, CanjeInvitacionView, CredencialViewSet,
    IntentoAccesoViewSet, InvitacionViewSet, PuntoAccesoViewSet, RegistroDuracionViewSet,
)

router = DefaultRouter()
router.register('personas', PersonaViewSet, basename='persona')
router.register('terrenos', TerrenoViewSet, basename='terreno')
router.register('viviendas', ViviendaViewSet, basename='vivienda')
router.register('puntos-acceso', PuntoAccesoViewSet, basename='punto-acceso')
router.register('intentos-acceso', IntentoAccesoViewSet, basename='intento-acceso')
# Consultas de solo lectura (sin POST, PUT, PATCH ni DELETE).
router.register('trabajadores-terreno', TrabajadorTerrenoViewSet, basename='trabajador-terreno')
router.register('autorizaciones-acceso', AutorizacionAccesoViewSet, basename='autorizacion-acceso')
router.register('credenciales', CredencialViewSet, basename='credencial')
# Invitaciones con QR y auditoría de sus duraciones.
router.register('invitaciones', InvitacionViewSet, basename='invitacion')
router.register('registros-duracion', RegistroDuracionViewSet, basename='registro-duracion')
urlpatterns = [
    path('admin/', admin.site.urls),
    path('api/info/', InfoView.as_view(), name='info'),
    path('api/token/', TokenObtainPairView.as_view(), name='token_obtain_pair'),
    path('api/token/refresh/', TokenRefreshView.as_view(), name='token_refresh'),
    # Operaciones de acceso. POST /api/intentos-acceso/ queda como alias del acceso por móvil.
    path('api/accesos/movil/', AccesoMovilView.as_view(), name='acceso-movil'),
    # Lectores: se autentican con X-Dispositivo-Clave, no con JWT.
    path('api/accesos/uid/', AccesoUidView.as_view(), name='acceso-uid'),
    # Canje de una invitación: público (sin JWT) y limitado por el throttle canje_qr.
    path('api/accesos/invitacion/', CanjeInvitacionView.as_view(), name='acceso-invitacion'),
    path('api/', include(router.urls)),
]

handler404 = 'config.views.error_404'
handler500 = 'config.views.error_500'
