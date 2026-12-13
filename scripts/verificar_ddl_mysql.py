"""Verifica er/modelo_fisico_mysql.sql sin un servidor MySQL.

1. Lo analiza con sqlglot en dialecto MySQL: cada sentencia debe ser válida.
2. Cada FOREIGN KEY debe apuntar a una tabla y una columna que existan en el mismo script.
3. Lo compara con la BD real (db.sqlite3, con las migraciones aplicadas) mediante
   connection.introspection. Para cada tabla revisa cuatro cosas: las mismas columnas, el mismo
   NULL / NOT NULL, las mismas FK (columna -> tabla.columna) y los mismos UNIQUE (de una columna y
   compuestos). El ORDEN de las columnas se informa aparte y no cuenta como diferencia: el script
   sigue el orden del modelo y, en la BD, las migraciones dejan al final las FK y los campos
   agregados después.

Uso (sqlglot no está en requirements.txt: se instala solo en el entorno virtual):

    .\\.venv\\Scripts\\python.exe -m pip install sqlglot
    .\\.venv\\Scripts\\python.exe scripts\\verificar_ddl_mysql.py

Termina con código 0 si no hay diferencias.
"""
import os
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
os.environ.setdefault('DEBUG', 'True')

try:
    import sqlglot
    from sqlglot import exp
except ImportError:
    sys.exit('Falta sqlglot: .\\.venv\\Scripts\\python.exe -m pip install sqlglot')

import django  # noqa: E402

django.setup()

from django.db import connection  # noqa: E402

ARCHIVO = BASE_DIR / 'er' / 'modelo_fisico_mysql.sql'


def leer_script(texto):
    """{tabla: {'columnas': [(nombre, nullable)], 'fks': {col: (tabla, col)}, 'unicos': {tuple}}}."""
    tablas = {}
    for sentencia in sqlglot.parse(texto, read='mysql'):
        if not isinstance(sentencia, exp.Create) or sentencia.kind != 'TABLE':
            continue
        esquema = sentencia.this
        nombre = esquema.this.name
        tabla = {'columnas': [], 'fks': {}, 'unicos': set()}
        for item in esquema.expressions:
            if isinstance(item, exp.ColumnDef):
                restricciones = [c.kind for c in item.constraints]
                no_nulo = any(isinstance(k, exp.NotNullColumnConstraint) and not k.args.get('allow_null')
                              for k in restricciones)
                tabla['columnas'].append((item.name, not no_nulo))
            elif isinstance(item, exp.UniqueColumnConstraint):
                columnas = tuple(c.name for c in item.this.expressions) if item.this else ()
                tabla['unicos'].add(columnas)
            elif isinstance(item, exp.Constraint):
                for parte in item.expressions:
                    if isinstance(parte, exp.ForeignKey):
                        referencia = parte.args['reference'].this
                        destino = referencia.this.name
                        col_destino = [c.name for c in referencia.expressions]
                        for columna in parte.expressions:
                            tabla['fks'][columna.name] = (destino, col_destino[0])
        tablas[nombre] = tabla
    return tablas


def leer_bd(nombres):
    tablas = {}
    with connection.cursor() as cursor:
        existentes = set(connection.introspection.table_names(cursor))
        for nombre in nombres:
            if nombre not in existentes:
                continue
            descripcion = connection.introspection.get_table_description(cursor, nombre)
            relaciones = connection.introspection.get_relations(cursor, nombre)
            restricciones = connection.introspection.get_constraints(cursor, nombre)
            tablas[nombre] = {
                'columnas': [(c.name, bool(c.null_ok)) for c in descripcion],
                'fks': {col: (destino, col_destino) for col, (col_destino, destino) in relaciones.items()},
                'unicos': {tuple(r['columns']) for r in restricciones.values()
                           if r['unique'] and not r['primary_key']},
            }
    return tablas


def comparar(script, bd):
    diferencias, orden = [], []
    for tabla in sorted(script):
        if tabla not in bd:
            diferencias.append(f'{tabla}: está en el script, pero no en la BD')
            continue
        s, b = script[tabla], bd[tabla]
        cols_s, cols_b = [c for c, _ in s['columnas']], [c for c, _ in b['columnas']]
        if set(cols_s) != set(cols_b):
            diferencias.append(f'{tabla}: columnas distintas. Solo en el script: {sorted(set(cols_s) - set(cols_b))}; '
                               f'solo en la BD: {sorted(set(cols_b) - set(cols_s))}')
        elif cols_s != cols_b:
            orden.append(tabla)
        nulos_b = dict(b['columnas'])
        for columna, nulo_s in s['columnas']:
            if columna in nulos_b and nulo_s != nulos_b[columna]:
                diferencias.append(f'{tabla}.{columna}: NULL en el script={nulo_s}, en la BD={nulos_b[columna]}')
        if s['fks'] != b['fks']:
            diferencias.append(f'{tabla}: FK distintas\n    script: {s["fks"]}\n    BD:     {b["fks"]}')
        if s['unicos'] != b['unicos']:
            diferencias.append(f'{tabla}: UNIQUE distintos\n    script: {sorted(s["unicos"])}\n'
                               f'    BD:     {sorted(b["unicos"])}')
    return diferencias, orden


def main():
    texto = ARCHIVO.read_text(encoding='utf-8')
    errores = []
    try:
        script = leer_script(texto)
    except sqlglot.errors.ParseError as error:
        sys.exit(f'sqlglot no pudo analizar el script:\n{error}')
    print(f'sqlglot (MySQL): {len(script)} CREATE TABLE analizados sin errores.')

    total_fk = 0
    for tabla, datos in script.items():
        columnas = {c for c, _ in datos['columnas']}
        for columna, (destino, col_destino) in datos['fks'].items():
            total_fk += 1
            if columna not in columnas:
                errores.append(f'{tabla}: la FK usa {columna}, que no es una columna de la tabla')
            if destino not in script:
                errores.append(f'{tabla}.{columna} -> {destino}: la tabla no está en el script')
            elif col_destino not in {c for c, _ in script[destino]['columnas']}:
                errores.append(f'{tabla}.{columna} -> {destino}.{col_destino}: la columna no existe')
    total_unicos = sum(len(d['unicos']) for d in script.values())
    print(f'FK: {total_fk}, todas apuntan a tablas y columnas del script: {"sí" if not errores else "NO"}.')
    print(f'UNIQUE: {total_unicos}.')

    diferencias, orden = comparar(script, leer_bd(script))
    print(f'Comparación con la BD real ({connection.settings_dict["NAME"]}): {len(diferencias)} diferencias '
          '(columnas, NULL, FK y UNIQUE).')
    if orden:
        print(f'Aviso: en {len(orden)} tablas el orden físico de las columnas es otro (lo fijan las migraciones), '
              f'con las mismas columnas: {", ".join(orden)}.')
    for linea in errores + diferencias:
        print(' -', linea)
    return 1 if errores or diferencias else 0


if __name__ == '__main__':
    sys.exit(main())
