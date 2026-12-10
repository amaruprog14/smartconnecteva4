from django.contrib import admin
from django.urls import include, path
from rest_framework.routers import DefaultRouter
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView
from config.views import InfoView
from personas.views import PersonaViewSet
from terrenos.views import TerrenoViewSet, TrabajadorTerrenoViewSet
from viviendas.views import ViviendaViewSet
from accesos.views import (
    AccesoMovilView, AccesoUidView, AutorizacionAccesoViewSet, CredencialViewSet, IntentoAccesoViewSet, PuntoAccesoViewSet,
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
urlpatterns = [
    path('admin/', admin.site.urls),
    path('api/info/', InfoView.as_view(), name='info'),
    path('api/token/', TokenObtainPairView.as_view(), name='token_obtain_pair'),
    path('api/token/refresh/', TokenRefreshView.as_view(), name='token_refresh'),
    # Operaciones de acceso. POST /api/intentos-acceso/ queda como alias del acceso por móvil.
    path('api/accesos/movil/', AccesoMovilView.as_view(), name='acceso-movil'),
    # Lectores: se autentican con X-Dispositivo-Clave, no con JWT.
    path('api/accesos/uid/', AccesoUidView.as_view(), name='acceso-uid'),
    path('api/', include(router.urls)),
]

handler404 = 'config.views.error_404'
handler500 = 'config.views.error_500'
