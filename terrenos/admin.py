from django.contrib import admin
from .models import OperadorTerreno, Terreno, TrabajadorTerreno

admin.site.register(Terreno)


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
