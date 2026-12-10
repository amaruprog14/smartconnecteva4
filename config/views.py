"""Vistas públicas y respuestas JSON para errores HTTP."""
from django.http import JsonResponse
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView


class InfoView(APIView):
    """Entrega información básica del proyecto sin exigir JWT."""
    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request):
        return Response({
            'autor': ['Amaru Marin', 'Sebastian Alzao'],
            'asignatura': 'Programación Back End',
            'proyecto': 'SmartConnect',
            'descripcion': (
                'Control de accesos a terrenos y conjuntos residenciales mediante UID, móvil y QR, '
                'con historial; la apertura es simulada.'
            ),
            'version': '1.0',
        })


def error_404(request, exception):
    """Responde en JSON cuando no existe la ruta solicitada."""
    return JsonResponse({'detail': 'El recurso solicitado no existe.'}, status=404)


def error_500(request):
    """Responde en JSON ante un error interno del servidor."""
    return JsonResponse({'detail': 'Error interno del servidor.'}, status=500)
