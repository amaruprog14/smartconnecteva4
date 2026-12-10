"""Ordenamiento de los listados con ?ordering=campo o ?ordering=-campo."""
from rest_framework.exceptions import ValidationError
from rest_framework.filters import OrderingFilter

PARAMETRO = 'ordering'


def ordenar(queryset, params, campos, predeterminado):
    """Ordena el queryset según ?ordering=, o según `predeterminado` si no viene.

    - campos: dict {nombre público: campo de la BD}. Solo esos nombres se aceptan; con
      cualquier otro (también vacío, con espacios o con varios campos separados por
      coma) responde 400 {"ordering": "Campo no permitido. Usa: ..."}.
    - "-" delante invierte el orden.
    - Siempre agrega id como desempate, con el mismo signo que el campo pedido: dos
      registros con el mismo valor quedan en un orden fijo, y las páginas no repiten
      ni saltan registros.
    """
    valor = params.get(PARAMETRO)
    if valor is None:
        valor = predeterminado
    descendente = valor.startswith('-')
    nombre = valor[1:] if descendente else valor
    if nombre not in campos:
        opciones = ', '.join(campos)
        raise ValidationError({PARAMETRO: (
            f'Campo no permitido. Usa: {opciones}; con - delante para orden descendente, por ejemplo -{next(iter(campos))}.'
        )})
    signo = '-' if descendente else ''
    orden = [signo + campos[nombre]]
    if campos[nombre] != 'id':
        orden.append(signo + 'id')
    return queryset.order_by(*orden)


class OrdenamientoFilter(OrderingFilter):
    """OrderingFilter propio, declarado como DEFAULT_FILTER_BACKENDS.

    Cada ViewSet declara:
    - campos_orden: dict {nombre público: campo de la BD}, por ejemplo
      {'terreno': 'terreno_id'};
    - orden_predeterminado: el orden sin ?ordering=, por ejemplo 'apellidos' o '-fecha_hora'.

    Solo actúa en los listados (action == 'list'). El detalle no se ordena y un
    ?ordering= en él no tiene efecto. Las participaciones (un @action) llaman a
    ordenar() a mano. Se aplica sobre get_queryset(), que ya trae el alcance y los
    filtros; la paginación viene después.
    """
    ordering_param = PARAMETRO

    def filter_queryset(self, request, queryset, view):
        if getattr(view, 'action', None) != 'list' or not hasattr(view, 'campos_orden'):
            return queryset
        return ordenar(queryset, request.query_params, view.campos_orden, view.orden_predeterminado)

    def get_valid_fields(self, queryset, view, context=None):
        # Lo usa la interfaz navegable de DRF para mostrar las opciones de orden.
        return [(nombre, nombre) for nombre in getattr(view, 'campos_orden', {})]
