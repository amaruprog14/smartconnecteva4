from django.contrib import admin
from .models import OperadorTerreno, Terreno, TrabajadorTerreno



@admin.register(Terreno)
class TerrenoAdmin(admin.ModelAdmin):
    list_display = ['codigo', 'nombre', 'administrador', 'duracion_invitacion_minutos']
    search_fields = ['codigo', 'nombre']
    # Se cambia con PATCH /api/terrenos/{id}/duracion-invitaciones/, que deja un RegistroDuracion.
    readonly_fields = ['duracion_invitacion_minutos']


@admin.register(TrabajadorTerreno)
class TrabajadorTerrenoAdmin(admin.ModelAdmin):
    list_display = ['persona', 'terreno', 'funcion', 'activo']
    list_filter = ['activo', 'terreno']
    search_fields = ['persona__nombres', 'persona__apellidos', 'funcion']


@admin.register(OperadorTerreno)
class OperadorTerrenoAdmin(admin.ModelAdmin):
    list_display = ['persona', 'terreno', 'activo']
    list_filter = ['activo', 'terreno']
    search_fields = ['persona__nombres', 'persona__apellidos', 'terreno__nombre', 'terreno__codigo']
