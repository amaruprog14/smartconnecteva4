"""Paginación obligatoria de todos los listados de la API."""
from rest_framework.pagination import PageNumberPagination


class PaginacionEstandar(PageNumberPagination):
    """Pagina siempre: todos los listados responden {count, next, previous, results}.

    Es la DEFAULT_PAGINATION_CLASS de config/settings.py, así que la usan todos los
    ListModelMixin. Las participaciones de una vivienda son un @action y la usan a
    mano (ViviendaViewSet.participaciones). Los detalles, /api/info/ y las respuestas
    de las operaciones (POST) no se paginan.

    - ?page=N elige la página (sin page, la primera). Una página inexistente, 0 o un
      page no numérico responde 404 {"detail": "Página inválida."}.
    - ?page_size=N cambia el tamaño de la página, hasta 100. Un valor mayor se recorta
      a 100 y uno inválido (0, negativo o no numérico) usa el tamaño predeterminado, 10:
      es el comportamiento estándar de DRF.

    La página se arma al final: después del alcance, de los filtros y del orden, que
    siempre termina en id (config/ordenamiento.py). Por eso las páginas no repiten ni
    saltan registros.
    """
    page_size = 10
    page_size_query_param = 'page_size'
    max_page_size = 100
    invalid_page_message = 'Página inválida.'
