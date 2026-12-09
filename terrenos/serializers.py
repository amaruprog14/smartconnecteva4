from rest_framework import serializers
from .models import Terreno, TrabajadorTerreno

class TerrenoSerializer(serializers.ModelSerializer):
    administrador_nombre = serializers.CharField(source='administrador.__str__', read_only=True)

    class Meta:
        model = Terreno
        fields = ['id', 'codigo', 'nombre', 'direccion', 'administrador', 'administrador_nombre',
                  'duracion_invitacion_minutos']
        # La duración se cambia con PATCH /api/terrenos/{id}/duracion-invitaciones/, que la audita.
        read_only_fields = ['id', 'administrador_nombre', 'duracion_invitacion_minutos']


class TrabajadorTerrenoSerializer(serializers.ModelSerializer):
    persona_nombre = serializers.CharField(source='persona.__str__', read_only=True)
    terreno_nombre = serializers.CharField(source='terreno.nombre', read_only=True)

    class Meta:
        model = TrabajadorTerreno
        fields = ['id', 'persona', 'persona_nombre', 'terreno', 'terreno_nombre', 'funcion', 'activo']
        read_only_fields = fields
