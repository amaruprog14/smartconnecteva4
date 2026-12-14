from django.contrib import admin, messages
from .models import AutorizacionAcceso, Credencial, Dispositivo, IntentoAcceso, Invitacion, PuntoAcceso, RegistroDuracion

@admin.register(PuntoAcceso)
class PuntoAccesoAdmin(admin.ModelAdmin):
    list_display = ['nombre', 'tipo', 'terreno', 'vivienda', 'activo']
    list_filter = ['tipo', 'activo', 'terreno']


@admin.register(AutorizacionAcceso)
class AutorizacionAccesoAdmin(admin.ModelAdmin):
    list_display = ['persona', 'punto_acceso', 'activa', 'valida_desde', 'valida_hasta']
    list_filter = ['activa', 'punto_acceso__terreno']
    search_fields = ['persona__nombres', 'persona__apellidos', 'punto_acceso__nombre']


@admin.register(Credencial)
class CredencialAdmin(admin.ModelAdmin):
    list_display = ['uid', 'persona', 'estado']
    list_filter = ['estado']
    search_fields = ['uid', 'persona__nombres', 'persona__apellidos']


@admin.register(IntentoAcceso)
class IntentoAccesoAdmin(admin.ModelAdmin):
    """Solo lectura: el historial no se agrega, edita ni elimina a mano."""
    list_display = ['fecha_hora', 'persona', 'punto_acceso', 'medio', 'resultado', 'motivo']
    list_filter = ['resultado', 'motivo', 'medio', 'punto_acceso__terreno']
    search_fields = ['persona__nombres', 'persona__apellidos', 'punto_acceso__nombre']
    date_hierarchy = 'fecha_hora'

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


def mostrar_clave(request, dispositivo, clave):
    """Muestra la clave una sola vez: no se guarda en texto plano y no se puede volver a consultar."""
    messages.warning(request, (
        f'Clave de "{dispositivo.nombre}": {clave} . Cópiala ahora y configúrala en el lector '
        '(header X-Dispositivo-Clave): no se vuelve a mostrar. Si se pierde, genera una nueva.'
    ))


@admin.register(Dispositivo)
class DispositivoAdmin(admin.ModelAdmin):
    """Lectores. La clave se genera al crear el dispositivo o con la acción "Generar nueva clave"."""
    list_display = ['nombre', 'punto_acceso', 'activo', 'mac', 'creado_en']
    list_filter = ['activo', 'punto_acceso__terreno']
    search_fields = ['nombre', 'mac', 'punto_acceso__nombre']
    fields = ['nombre', 'punto_acceso', 'mac', 'activo', 'creado_en']
    readonly_fields = ['creado_en']
    actions = ['generar_nueva_clave']

    def save_model(self, request, obj, form, change):
        clave = None if change else obj.generar_clave()
        super().save_model(request, obj, form, change)
        if clave:
            mostrar_clave(request, obj, clave)

    @admin.action(description='Generar nueva clave')
    def generar_nueva_clave(self, request, queryset):
        # La clave anterior deja de servir en cuanto se guarda la nueva.
        for dispositivo in queryset:
            clave = dispositivo.generar_clave()
            dispositivo.save(update_fields=['clave_hash'])
            mostrar_clave(request, dispositivo, clave)


class SoloLecturaAdmin(admin.ModelAdmin):
    """Se consulta en el admin, pero no se agrega, edita ni elimina a mano."""

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Invitacion)
class InvitacionAdmin(SoloLecturaAdmin):
    """Las invitaciones se crean, revocan y ajustan por la API, con sus reglas y su auditoría.

    El código del QR no se muestra aquí: solo lo ven el solicitante y el administrador del
    terreno en la API.
    """
    list_display = ['nombre_invitado', 'solicitante', 'punto_acceso', 'estado', 'emitida_en', 'vence_en']
    list_filter = ['estado', 'punto_acceso__terreno']
    search_fields = ['nombre_invitado', 'solicitante__nombres', 'solicitante__apellidos']
    exclude = ['codigo']
    date_hierarchy = 'emitida_en'


@admin.register(RegistroDuracion)
class RegistroDuracionAdmin(SoloLecturaAdmin):
    list_display = ['fecha', 'terreno', 'invitacion', 'usuario', 'valor_anterior', 'valor_nuevo']
    list_filter = ['terreno']
    date_hierarchy = 'fecha'
