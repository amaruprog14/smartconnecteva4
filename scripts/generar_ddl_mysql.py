"""Genera er/modelo_fisico_mysql.sql: el modelo físico de SmartConnect para MySQL 8 (InnoDB, utf8mb4).

Recorre los modelos REALES (apps.get_models() y _meta), no una lista escrita a mano: si cambia
un modelo y se vuelve a ejecutar, el SQL cambia con él. Sirve para abrir el modelo en MySQL
Workbench (File > Import > Reverse Engineer MySQL Create Script) y dibujar el diagrama.

Uso, desde la carpeta de manage.py:

    .\\.venv\\Scripts\\python.exe scripts\\generar_ddl_mysql.py            # escribe er/modelo_fisico_mysql.sql
    .\\.venv\\Scripts\\python.exe scripts\\generar_ddl_mysql.py --salida -  # lo muestra en pantalla

Cómo se arma cada parte:
- Tablas: las de las apps del dominio (personas, terrenos, viviendas y accesos) y auth_user. Se
  omiten las internas de Django (sesiones, contenttypes, permisos, grupos, admin log, migraciones).
- Nombres: db_table y column reales (personas_persona, usuario_id...).
- Tipos: el diccionario _data_types del backend MySQL de Django (django/db/backends/mysql/base.py),
  leído del archivo sin importarlo, porque ese módulo exige mysqlclient. Una FK toma el tipo de la
  columna a la que apunta (int). "integer" se escribe "int", que en MySQL es lo mismo.
- CHECK: solo los que Django crea por el tipo de campo (`col` >= 0 en los Positive*Field, igual
  que en SQLite). No se agregan otros: los validadores van como COMMENT.
- Índices: PRIMARY KEY; UNIQUE de unique=True (con el nombre que MySQL le da, el de la columna);
  UniqueConstraint con su nombre; Meta.indexes con su nombre; y un KEY por cada FK, salvo que la
  columna ya sea UNIQUE por sí sola. Los nombres generados usan la misma función de Django
  (_create_index_name) con el largo máximo de MySQL (64).
- FOREIGN KEY: CONSTRAINT con nombre y ON DELETE según on_delete: PROTECT -> RESTRICT,
  CASCADE -> CASCADE, SET_NULL -> SET NULL.

  OJO: en Django la integridad la aplica también el ORM. Django crea las FK en la BD sin
  ON DELETE y es el ORM el que, al borrar, revisa PROTECT (ProtectedError, que la API convierte
  en 409), borra en cascada o pone NULL. Este script escribe esas mismas reglas como ON DELETE para
  que el modelo físico las muestre; el resultado es equivalente.
"""
import argparse
import ast
import os
import sys
from pathlib import Path
from types import SimpleNamespace

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
os.environ.setdefault('DEBUG', 'True')  # Solo lee los modelos: no necesita el .env del servidor.

import django  # noqa: E402

django.setup()

import django.core.validators  # noqa: E402
from django.apps import apps  # noqa: E402
from django.db import connection, models  # noqa: E402
from django.db.backends.base.schema import BaseDatabaseSchemaEditor  # noqa: E402

APPS_DOMINIO = ('personas', 'terrenos', 'viviendas', 'accesos')
TABLAS_EXTRA = ('auth_user',)
SALIDA = BASE_DIR / 'er' / 'modelo_fisico_mysql.sql'
MAX_NOMBRE_MYSQL = 64
ON_DELETE = {models.PROTECT: 'RESTRICT', models.CASCADE: 'CASCADE', models.SET_NULL: 'SET NULL'}
CHECK_POSITIVOS = ('PositiveBigIntegerField', 'PositiveIntegerField', 'PositiveSmallIntegerField')


def tipos_mysql_de_django():
    """El diccionario _data_types de DatabaseWrapper en django/db/backends/mysql/base.py."""
    fuente = Path(django.__file__).parent / 'db' / 'backends' / 'mysql' / 'base.py'
    arbol = ast.parse(fuente.read_text(encoding='utf-8'))
    for nodo in ast.walk(arbol):
        if isinstance(nodo, ast.ClassDef) and nodo.name == 'DatabaseWrapper':
            for asignacion in nodo.body:
                if isinstance(asignacion, ast.Assign) and any(
                        getattr(t, 'id', None) == '_data_types' for t in asignacion.targets):
                    return ast.literal_eval(asignacion.value)
    raise RuntimeError(f'No se encontró _data_types en {fuente}')


TIPOS = tipos_mysql_de_django()


def nombre_indice(tabla, columnas, sufijo=''):
    """Mismo algoritmo que Django (_create_index_name), con el máximo de 64 caracteres de MySQL."""
    editor = SimpleNamespace(connection=SimpleNamespace(ops=SimpleNamespace(max_name_length=lambda: MAX_NOMBRE_MYSQL)))
    return BaseDatabaseSchemaEditor._create_index_name(editor, tabla, columnas, sufijo)


def q(nombre):
    return f'`{nombre}`'


def literal(texto):
    return "'" + str(texto).replace('\\', '\\\\').replace("'", "''") + "'"


def modelos_incluidos():
    elegidos = [m for m in apps.get_models()
                if m._meta.app_label in APPS_DOMINIO or m._meta.db_table in TABLAS_EXTRA]
    return [m for m in elegidos if m._meta.managed and not m._meta.proxy]


def tipo_columna(campo):
    """Tipo MySQL de la columna, como lo crearía el backend MySQL de Django."""
    if campo.is_relation:
        campo = campo.target_field  # La FK guarda el valor de la columna destino (el id).
        interno = campo.get_internal_type()
        interno = {'AutoField': 'IntegerField', 'BigAutoField': 'BigIntegerField',
                   'SmallAutoField': 'SmallIntegerField'}.get(interno, interno)
    else:
        interno = campo.get_internal_type()
    patron = TIPOS[interno]
    tipo = patron % campo.db_type_parameters(connection)
    # El AUTO_INCREMENT del tipo de Django se escribe después de NOT NULL (int NOT NULL AUTO_INCREMENT).
    return tipo.replace(' AUTO_INCREMENT', '').replace('integer', 'int').replace('UNSIGNED', 'unsigned')


def comentario(campo):
    """Valores permitidos (choices) y validadores del modelo (mínimo o rango), como COMMENT."""
    partes = []
    if campo.choices:
        partes.append('|'.join(str(valor) for valor, _ in campo.flatchoices))
    minimo = maximo = None
    for validador in campo._validators:  # Solo los declarados en el modelo, no los implícitos.
        if isinstance(validador, django.core.validators.MinLengthValidator):
            partes.append(f'mín. {validador.limit_value} caracteres')
        elif isinstance(validador, django.core.validators.MinValueValidator):
            minimo = validador.limit_value
        elif isinstance(validador, django.core.validators.MaxValueValidator):
            maximo = validador.limit_value
        elif isinstance(validador, django.core.validators.RegexValidator):
            partes.append(f'formato {validador.regex.pattern}')
    if minimo is not None and maximo is not None:
        partes.append(f'{minimo} a {maximo}')
    elif minimo is not None:
        partes.append(f'mín. {minimo}')
    elif maximo is not None:
        partes.append(f'máx. {maximo}')
    return '; '.join(partes)


def columnas_de(modelo, nombres_campo):
    return [modelo._meta.get_field(nombre).column for nombre in nombres_campo]


def ddl_tabla(modelo):
    meta = modelo._meta
    tabla = meta.db_table
    lineas, fks = [], []
    for campo in meta.local_fields:
        definicion = f'  {q(campo.column)} {tipo_columna(campo)} {"NULL" if campo.null else "NOT NULL"}'
        if campo.primary_key and campo.get_internal_type() in ('AutoField', 'BigAutoField', 'SmallAutoField'):
            definicion += ' AUTO_INCREMENT'
        nota = comentario(campo)
        if nota:
            definicion += f' COMMENT {literal(nota)}'
        if not campo.is_relation and campo.get_internal_type() in CHECK_POSITIVOS:
            definicion += f' CHECK ({q(campo.column)} >= 0)'  # En MySQL, el CHECK va después de COMMENT.
        lineas.append(definicion)
        if campo.is_relation and campo.db_constraint:
            fks.append(campo)

    claves = [f'  PRIMARY KEY ({q(meta.pk.column)})']
    unicas_simples = set()
    for campo in meta.local_fields:
        if campo.unique and not campo.primary_key:
            unicas_simples.add(campo.column)
            claves.append(f'  UNIQUE KEY {q(campo.column)} ({q(campo.column)})')
    for restriccion in meta.constraints:
        if isinstance(restriccion, models.UniqueConstraint) and restriccion.fields and restriccion.condition is None:
            cols = ', '.join(q(c) for c in columnas_de(modelo, restriccion.fields))
            claves.append(f'  UNIQUE KEY {q(restriccion.name)} ({cols})')
    for juego in meta.unique_together:
        columnas = columnas_de(modelo, juego)
        cols = ', '.join(q(c) for c in columnas)
        claves.append(f'  UNIQUE KEY {q(nombre_indice(tabla, columnas, "_uniq"))} ({cols})')
    for indice in meta.indexes:
        columnas = columnas_de(modelo, [f.lstrip('-') for f in indice.fields])
        cols = ', '.join(q(c) for c in columnas)
        claves.append(f'  KEY {q(indice.name)} ({cols})')
    for campo in fks:
        if campo.column not in unicas_simples:
            claves.append(f'  KEY {q(nombre_indice(tabla, [campo.column]))} ({q(campo.column)})')
    restricciones = []
    for campo in fks:
        destino = campo.related_model._meta.db_table
        columna_destino = campo.target_field.column
        nombre = nombre_indice(tabla, [campo.column], f'_fk_{destino}_{columna_destino}')
        on_delete = ON_DELETE[campo.remote_field.on_delete]
        restricciones.append(
            f'  CONSTRAINT {q(nombre)} FOREIGN KEY ({q(campo.column)}) '
            f'REFERENCES {q(destino)} ({q(columna_destino)}) ON DELETE {on_delete}'
        )

    cuerpo = ',\n'.join(lineas + claves + restricciones)
    titulo = f'{meta.app_label}.{meta.object_name}'
    return (f'-- {titulo}: {meta.verbose_name_plural}\n'
            f'CREATE TABLE {q(tabla)} (\n{cuerpo}\n'
            f') ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;\n'), fks


def ordenar_por_dependencias(modelos):
    """Primero las tablas referenciadas: así el script funciona también sin FOREIGN_KEY_CHECKS=0."""
    pendientes = {m._meta.db_table: m for m in modelos}
    ordenados, listos = [], set()
    while pendientes:
        avance = False
        for tabla, modelo in sorted(pendientes.items()):
            destinos = {c.related_model._meta.db_table for c in modelo._meta.local_fields
                        if c.is_relation and c.related_model._meta.db_table != tabla}
            if destinos <= listos:
                ordenados.append(modelo)
                listos.add(tabla)
                del pendientes[tabla]
                avance = True
                break
        if not avance:  # Ciclo: se resuelve con FOREIGN_KEY_CHECKS=0.
            tabla = sorted(pendientes)[0]
            ordenados.append(pendientes.pop(tabla))
            listos.add(tabla)
    return ordenados


def generar():
    modelos = ordenar_por_dependencias(modelos_incluidos())
    tablas = {m._meta.db_table for m in modelos}
    bloques, total_fk, total_unique = [], 0, 0
    for modelo in modelos:
        ddl, fks = ddl_tabla(modelo)
        for campo in fks:
            destino = campo.related_model._meta.db_table
            if destino not in tablas:
                raise RuntimeError(f'{modelo._meta.db_table}.{campo.column} apunta a {destino}, que no está en el script')
        total_fk += len(fks)
        total_unique += ddl.count('UNIQUE KEY')
        bloques.append(ddl)
    encabezado = (
        '-- Modelo físico de SmartConnect para MySQL 8 (InnoDB, utf8mb4).\n'
        '-- GENERADO por scripts/generar_ddl_mysql.py desde los modelos de Django: no editar a mano.\n'
        '-- Para regenerarlo: .\\.venv\\Scripts\\python.exe scripts\\generar_ddl_mysql.py\n'
        '-- ON DELETE refleja on_delete del modelo; en Django la integridad la aplica también el ORM.\n'
        f'-- {len(modelos)} tablas, {total_fk} FOREIGN KEY y {total_unique} UNIQUE.\n\n'
        'SET NAMES utf8mb4;\n'
        'SET FOREIGN_KEY_CHECKS = 0;\n\n'
    )
    pie = 'SET FOREIGN_KEY_CHECKS = 1;\n'
    return encabezado + '\n'.join(bloques) + '\n' + pie, len(modelos), total_fk, total_unique


def main():
    parser = argparse.ArgumentParser(description='Genera el modelo físico MySQL desde los modelos de Django.')
    parser.add_argument('--salida', default=str(SALIDA), help='Archivo de salida, o - para la pantalla')
    args = parser.parse_args()
    sql, tablas, fks, unicas = generar()
    if args.salida == '-':
        sys.stdout.write(sql)
    else:
        Path(args.salida).write_text(sql, encoding='utf-8', newline='\n')
        print(f'{args.salida}: {tablas} tablas, {fks} FOREIGN KEY y {unicas} UNIQUE.')


if __name__ == '__main__':
    main()
