"""Consulta del historial de intentos: filtros por query param.

Los filtros se aplican sobre un queryset que ya viene limitado por alcance
(config.permissions.filtrar_intentos), así que nunca amplían lo que el usuario
puede ver: filtrar por otra persona solo devuelve una lista vacía. El orden
(-fecha_hora por defecto) y la paginación son los de todos los listados:
config/ordenamiento.py y config/paginacion.py.
"""
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo
from rest_framework.exceptions import ValidationError
from config.filtros import entero_param
from .models import IntentoAcceso

# Las fechas del filtro son días calendario de Chile, no de UTC.
ZONA_HISTORIAL = ZoneInfo('America/Santiago')
RESULTADOS = {valor.lower(): valor for valor in IntentoAcceso.Resultado.values}
FORMATO_FECHA = '%Y-%m-%d'


def inicio_del_dia(fecha):
    return datetime.combine(fecha, time.min, tzinfo=ZONA_HISTORIAL)


def leer_fecha(params, nombre, errores):
    valor = params.get(nombre)
    if valor is None:
        return None
    try:
        return datetime.strptime(valor, FORMATO_FECHA).date()
    except ValueError:
        errores[nombre] = 'Usa una fecha válida con el formato AAAA-MM-DD, por ejemplo 2026-11-15.'
        return None


def filtrar_historial(queryset, params):
    """Aplica ?persona, ?acceso, ?terreno, ?resultado, ?fecha_desde y ?fecha_hasta (combinables)."""
    errores = {}
    persona = entero_param(params, 'persona', errores)
    acceso = entero_param(params, 'acceso', errores)
    terreno = entero_param(params, 'terreno', errores)
    resultado = params.get('resultado')
    if resultado is not None:
        resultado = RESULTADOS.get(resultado.lower())
        if resultado is None:
            errores['resultado'] = 'Usa permitido o denegado.'
    desde = leer_fecha(params, 'fecha_desde', errores)
    hasta = leer_fecha(params, 'fecha_hasta', errores)
    if desde and hasta and desde > hasta:
        errores['fecha_desde'] = 'fecha_desde no puede ser posterior a fecha_hasta.'
    if errores:
        raise ValidationError(errores)

    if persona is not None:
        queryset = queryset.filter(persona_id=persona)
    if acceso is not None:
        queryset = queryset.filter(punto_acceso_id=acceso)
    if terreno is not None:
        queryset = queryset.filter(punto_acceso__terreno_id=terreno)
    if resultado is not None:
        queryset = queryset.filter(resultado=resultado)
    if desde is not None:
        queryset = queryset.filter(fecha_hora__gte=inicio_del_dia(desde))
    if hasta is not None:
        # Incluye el día completo: hasta el inicio del día siguiente, sin incluirlo.
        queryset = queryset.filter(fecha_hora__lt=inicio_del_dia(hasta + timedelta(days=1)))
    return queryset
