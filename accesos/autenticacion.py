"""Autenticación de los lectores (Dispositivo) con el header X-Dispositivo-Clave."""
from django.contrib.auth.models import AnonymousUser
from rest_framework.authentication import BaseAuthentication
from rest_framework.exceptions import AuthenticationFailed
from rest_framework.permissions import BasePermission
from .models import Dispositivo

HEADER = 'X-Dispositivo-Clave'
META = 'HTTP_X_DISPOSITIVO_CLAVE'


class DispositivoAuthentication(BaseAuthentication):
    """Identifica al lector por su clave: "X-Dispositivo-Clave: <clave>".

    La clave se compara contra el hash guardado (Dispositivo.por_clave). Sin header,
    con una clave que no corresponde a ningún dispositivo o con un dispositivo
    inactivo, responde 401 JSON. Es la única autenticación de las rutas de los
    lectores: un JWT (de un residente o de cualquier cuenta) no sirve en ellas.

    Devuelve (AnonymousUser, dispositivo): no hay una cuenta de usuario detrás, y
    la vista lee el dispositivo en request.auth.
    """

    def authenticate(self, request):
        clave = request.META.get(META, '').strip()
        if not clave:
            raise AuthenticationFailed(f'Falta el header {HEADER} con la clave del dispositivo.')
        dispositivo = Dispositivo.por_clave(clave)
        if dispositivo is None:
            raise AuthenticationFailed('La clave del dispositivo no es válida.')
        if not dispositivo.activo:
            raise AuthenticationFailed('El dispositivo está inactivo.')
        return AnonymousUser(), dispositivo

    def authenticate_header(self, request):
        # Con un valor aquí, DRF responde 401 (y no 403) cuando falla la autenticación.
        return HEADER


class DispositivoAutenticadoPermission(BasePermission):
    """La petición viene de un dispositivo autenticado (request.auth es un Dispositivo)."""
    message = 'Esta ruta es solo para dispositivos.'

    def has_permission(self, request, view):
        return isinstance(request.auth, Dispositivo)
