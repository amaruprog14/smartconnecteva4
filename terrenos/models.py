from django.core.validators import MaxValueValidator, MinLengthValidator, MinValueValidator
from django.db import models

class Terreno(models.Model):
    codigo = models.CharField(max_length=20, unique=True)
    nombre = models.CharField(max_length=100, validators=[MinLengthValidator(3)])
    direccion = models.CharField(max_length=200)
    administrador = models.ForeignKey(
        'personas.Persona',
        on_delete=models.PROTECT,
        related_name='terrenos_administrados',
    )
    # Duración predeterminada de las invitaciones QR nuevas (1 minuto a 24 horas). Solo se cambia con
    # PATCH /api/terrenos/{id}/duracion-invitaciones/, que deja un RegistroDuracion.
    duracion_invitacion_minutos = models.PositiveSmallIntegerField(
        default=30, validators=[MinValueValidator(1), MaxValueValidator(1440)],
    )

    class Meta:
        ordering = ['id']

    def __str__(self):
        return self.nombre


class TrabajadorTerreno(models.Model):
    """Persona que trabaja en un terreno (conserje, jardinero, guardia) sin vivir en una vivienda."""

    # CASCADE: el vínculo laboral no tiene sentido sin la persona.
    persona = models.ForeignKey('personas.Persona', on_delete=models.CASCADE, related_name='trabajos')
    # PROTECT: no se elimina un terreno mientras tenga trabajadores registrados.
    terreno = models.ForeignKey(Terreno, on_delete=models.PROTECT, related_name='trabajadores')
    funcion = models.CharField(max_length=100)
    activo = models.BooleanField(default=True)

    class Meta:
        ordering = ['id']
        verbose_name = 'trabajador del terreno'
        verbose_name_plural = 'trabajadores del terreno'
        constraints = [
            models.UniqueConstraint(fields=['persona', 'terreno'], name='trabajador_unico_por_terreno'),
        ]

    def __str__(self):
        return f'{self.persona} - {self.funcion} en {self.terreno}'


class OperadorTerreno(models.Model):
    """Persona que opera un terreno (por ejemplo, conserjería o guardia): consulta, pero no modifica.

    Un operador activo ve las personas vinculadas al terreno, el terreno, sus viviendas, sus
    puntos de acceso y el historial de esos puntos (config/permissions.py). No puede crear,
    editar ni borrar nada de ese terreno: 403.
    """

    # CASCADE: el vínculo no tiene sentido sin la persona.
    persona = models.ForeignKey('personas.Persona', on_delete=models.CASCADE, related_name='operaciones')
    # PROTECT: no se elimina un terreno mientras tenga operadores registrados.
    terreno = models.ForeignKey(Terreno, on_delete=models.PROTECT, related_name='operadores')
    activo = models.BooleanField(default=True)

    class Meta:
        ordering = ['id']
        verbose_name = 'operador del terreno'
        verbose_name_plural = 'operadores del terreno'
        constraints = [
            models.UniqueConstraint(fields=['persona', 'terreno'], name='operador_unico_por_terreno'),
        ]

    def __str__(self):
        return f'{self.persona} - operador de {self.terreno}'
