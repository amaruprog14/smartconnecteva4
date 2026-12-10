from django.utils import timezone
from rest_framework import serializers
from .models import AutorizacionAcceso, Credencial, IntentoAcceso, PuntoAcceso
from .reglas import autorizacion_vigente

class PuntoAccesoSerializer(serializers.ModelSerializer):
    terreno_nombre = serializers.CharField(source='terreno.nombre', read_only=True)

    class Meta:
        model = PuntoAcceso
        fields = ['id', 'terreno', 'terreno_nombre', 'vivienda', 'nombre', 'tipo', 'activo']
        read_only_fields = ['id', 'terreno_nombre']

    def validate(self, attrs):
        # En PATCH puede venir solo uno de los dos campos: se completa con el valor guardado.
        terreno = attrs.get('terreno', getattr(self.instance, 'terreno', None))
        vivienda = attrs.get('vivienda', getattr(self.instance, 'vivienda', None))
        if vivienda is not None and terreno is not None and vivienda.terreno_id != terreno.pk:
            raise serializers.ValidationError(
                {'vivienda': 'La vivienda debe pertenecer al mismo terreno del punto de acceso.'}
            )
        return attrs


class IntentoAccesoSerializer(serializers.ModelSerializer):
    """Respuesta de un intento registrado. Todo lo calcula el servidor."""
    acceso = serializers.IntegerField(source='punto_acceso_id', read_only=True)
    acceso_nombre = serializers.CharField(source='punto_acceso.nombre', read_only=True)
    terreno = serializers.IntegerField(source='punto_acceso.terreno_id', read_only=True)
    persona_nombre = serializers.SerializerMethodField()
    # Texto legible del motivo, por ejemplo "Autorización vigente" para AUTORIZADO.
    motivo_descripcion = serializers.CharField(source='get_motivo_display', read_only=True)

    class Meta:
        model = IntentoAcceso
        fields = ['id', 'acceso', 'acceso_nombre', 'terreno', 'persona', 'persona_nombre', 'medio', 'credencial',
                  'fecha_hora', 'resultado', 'motivo', 'motivo_descripcion', 'contexto_proximidad', 'uid_recibido',
                  'estado_dispositivo']
        read_only_fields = fields

    def get_persona_nombre(self, intento):
        # persona es null cuando el uid recibido no corresponde a ninguna credencial.
        return str(intento.persona) if intento.persona_id else None


class SolicitudIntentoSerializer(serializers.Serializer):
    """Body de POST /api/accesos/movil/ (y su alias): solo el id del punto de acceso."""
    # Tope del id entero de la BD: un número mayor no es un id válido (400).
    acceso = serializers.IntegerField(max_value=2147483647)


class SolicitudUidSerializer(serializers.Serializer):
    """Body de POST /api/accesos/uid/: el uid leído y, opcionalmente, el punto (debe ser el del dispositivo)."""
    uid = serializers.CharField(max_length=64)
    acceso = serializers.IntegerField(max_value=2147483647, required=False)


class AutorizacionAccesoSerializer(serializers.ModelSerializer):
    persona_nombre = serializers.CharField(source='persona.__str__', read_only=True)
    punto_acceso_nombre = serializers.CharField(source='punto_acceso.nombre', read_only=True)
    terreno = serializers.IntegerField(source='punto_acceso.terreno_id', read_only=True)
    vigente = serializers.SerializerMethodField()

    class Meta:
        model = AutorizacionAcceso
        fields = ['id', 'persona', 'persona_nombre', 'punto_acceso', 'punto_acceso_nombre', 'terreno', 'activa',
                  'valida_desde', 'valida_hasta', 'vigente']
        read_only_fields = fields

    def get_vigente(self, autorizacion):
        """Activa y dentro de sus fechas ahora: lo mismo que revisan las reglas 3 y 4 de decidir_acceso."""
        return autorizacion_vigente(autorizacion, self.context.get('ahora') or timezone.now())


class CredencialSerializer(serializers.ModelSerializer):
    persona_nombre = serializers.CharField(source='persona.__str__', read_only=True)

    class Meta:
        model = Credencial
        fields = ['id', 'uid', 'persona', 'persona_nombre', 'estado']
        read_only_fields = fields
