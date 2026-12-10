from django.db.models.deletion import ProtectedError
from rest_framework import status
from rest_framework.exceptions import APIException
from rest_framework.response import Response


class Conflicto(APIException):
    """409 para reglas de borrado que on_delete no expresa por sí solo."""
    status_code = status.HTTP_409_CONFLICT
    default_detail = 'El registro no se puede eliminar en su estado actual.'
    default_code = 'conflicto'


class EliminacionProtegidaMixin:
    """Responde 409 cuando on_delete=PROTECT impide eliminar el registro.

    Cada ViewSet define `mensaje_protegido` explicando qué hay que reasignar o
    eliminar antes, o redefine `mensaje_proteccion` si el motivo depende de qué
    registros bloquean el borrado. Así el cliente recibe un motivo claro en vez
    de un error 500.
    """
    mensaje_protegido = 'El registro tiene datos relacionados y no se puede eliminar.'

    def destroy(self, request, *args, **kwargs):
        instancia = self.get_object()
        try:
            self.perform_destroy(instancia)
        except ProtectedError as error:
            return Response({'detail': self.mensaje_proteccion(error)}, status=status.HTTP_409_CONFLICT)
        return Response(status=status.HTTP_204_NO_CONTENT)

    def mensaje_proteccion(self, error):
        return self.mensaje_protegido


def protegido_por(error, modelo):
    """True si alguno de los registros que impiden el borrado es del modelo indicado."""
    return any(isinstance(objeto, modelo) for objeto in error.protected_objects)
