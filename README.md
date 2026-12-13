# SmartConnect · Evaluación 4 · Control de accesos con historial, paginación y ordenamiento

API REST local para SmartConnect (Programación Back End, TI3041). Usa Django 5.2, Django REST Framework 3.16, Simple JWT y SQLite.

**Equipo:** Amaru Marin y Sebastian Alzao · **Repositorio:** <https://github.com/amaruprog14/smartconnect>

## 1. Qué incluye

| Requisito | Dónde está |
| --- | --- |
| Cuatro CRUD maestros (entrega 2) | `/api/personas/`, `/api/terrenos/`, `/api/viviendas/` y `/api/puntos-acceso/` |
| Asignar personas a viviendas (entrega 2) | `POST /api/viviendas/{id}/participaciones/` (sección 9) |
| Login JWT con renovación y permisos por alcance (entrega 2) | `POST /api/token/`, `POST /api/token/refresh/` y `config/permissions.py` |
| **Control de accesos** | `POST /api/accesos/movil/` (alias `POST /api/intentos-acceso/`): registra un intento por móvil y decide si se permite (sección 10) |
| **Historial (Clase 4)** | `GET /api/intentos-acceso/` con alcance, filtros, orden y paginación (sección 11) |
| **Paginación y ordenamiento (Evaluación 4)** | Todos los listados: `page`, `page_size` y `ordering`, con desempate por `id` (sección 7) |
| **Semillas (Clase 4)** | `manage.py seed_demo`: unos 100 registros por tabla maestra con su historial (sección 3) |
| **Operador de terreno (Evaluación 4)** | `OperadorTerreno`: consulta personas, terreno, viviendas, puntos e historial de su terreno, sin modificar nada; cuenta de demo `olga` (sección 8) |
| **Acceso por UID (Evaluación 4)** | `POST /api/accesos/uid/` desde un lector autenticado con `X-Dispositivo-Clave` (sección 10) |
| Medios de acceso (Evaluación 4) | `medio` = `uid`, `movil` o `qr`; credenciales `ACTIVA`, `BLOQUEADA` o `REVOCADA`; `motivo_descripcion` en la respuesta (sección 10) |
| ER actualizado | Carpeta [`er/`](er/) y sección 12 |
| Colección de Apidog | [`apidog/SmartConnect.postman_collection.json`](apidog/SmartConnect.postman_collection.json) (149 peticiones) |
| Configuración y despliegue | Variables de entorno en `.env` ([`.env.example`](.env.example)) y guía de AWS en [`despliegue/`](despliegue/GUIA_AWS.md) (sección 20) |

| Integrante | Responsabilidades |
| --- | --- |
| Amaru Marin | Tester |
| Sebastian Alzao | Programador |

## 2. Requisitos

- Python 3.12 o superior (el proyecto se probó con Python 3.14).
- Git (incluye **Git Bash**), un editor como VS Code y Apidog.

Comprueba la versión de Python. Usa el comando que te funcione en tu terminal:

```bash
python --version      # Git Bash, macOS y Linux
py --version          # Windows (PowerShell o Git Bash, si `python` no responde)
```

## 3. Instalación, migraciones y datos de prueba

Elige **una** de las dos variantes según tu terminal. Siempre se ejecuta dentro de la carpeta que contiene `manage.py`, y cada línea por separado.

### Opción A · Git Bash (Windows)

```bash
git clone https://github.com/amaruprog14/smartconnect.git
cd smartconnect
cp .env.example .env

python -m venv .venv
source .venv/Scripts/activate

python -m pip install -r requirements.txt
python manage.py migrate
python manage.py seed_demo
python manage.py runserver
```

- `source .venv/Scripts/activate` activa el entorno: el prompt muestra `(.venv)` y desde ahí basta con `python`.
- Cada vez que abras una terminal nueva, repite solo `source .venv/Scripts/activate`.
- Si `python` no se reconoce, usa `py -m venv .venv` para crear el entorno.
- **Sin activar el entorno**, también puedes llamar directamente al Python del entorno: `.venv/Scripts/python.exe manage.py runserver` (con barras `/`, nunca con `\`).

### Opción B · PowerShell (Windows)

```powershell
Copy-Item .env.example .env
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py seed_demo
.\.venv\Scripts\python.exe manage.py runserver
```

No hace falta activar `.venv` ni cambiar la política de ejecución de PowerShell.

### Opción C · macOS y Linux

```bash
cp .env.example .env
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python manage.py migrate
python manage.py seed_demo
python manage.py runserver
```

### Qué hace cada comando

1. `cp .env.example .env` (o `Copy-Item` en PowerShell) crea la configuración local con `DEBUG=True`. **Es obligatorio:** sin `.env`, el proyecto arranca con `DEBUG=False` y se detiene con `ImproperlyConfigured: Falta SECRET_KEY` (sección 20). El `.env` no se sube al repositorio.
2. `python -m venv .venv` crea un entorno de paquetes propio del proyecto.
3. `pip install -r requirements.txt` instala Django, DRF, Simple JWT y los paquetes de configuración y despliegue (python-dotenv, dj-database-url, whitenoise y gunicorn).
4. `migrate` aplica las migraciones y crea o actualiza `db.sqlite3`.
5. `seed_demo` carga los datos de prueba (ver más abajo).
6. `runserver` inicia la API en `http://127.0.0.1:8000`. La terminal queda ocupada; se detiene con `Ctrl+C`.

A partir de aquí, los comandos del README se escriben como `python manage.py ...` y asumen el entorno activado. Si no lo activaste, reemplaza `python` por `.venv/Scripts/python.exe` (Git Bash) o `.\.venv\Scripts\python.exe` (PowerShell).
### Datos de prueba: `cargar_demo` y `seed_demo`

| Comando | Qué carga |
| --- | --- |
| `manage.py cargar_demo` | Las cuentas de la sección 4 y los escenarios base: 7 personas, 3 terrenos, 3 viviendas, 5 puntos de acceso, 1 trabajador, 4 autorizaciones, 7 credenciales (RFID-0001 a RFID-0006, activas, y RFID-9002, la tarjeta anterior de Diego, bloqueada), 2 lectores, 1 operadora y un historial base de 16 intentos con fechas fijas. Basta para la mayoría de los tests |
| `manage.py seed_demo` | Ejecuta `cargar_demo` y agrega datos ficticios masivos hasta unos 100 registros por tabla maestra |

Conteos después de `seed_demo` (iguales en la primera y en la segunda ejecución):

| Usuarios | Personas | Terrenos | Viviendas | Participaciones | Puntos de acceso | Trabajadores | Autorizaciones | Credenciales | Intentos | Dispositivos | Operadores |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 6 | 101 | 95 | 100 | 179 | 105 | 31 | 222 | 97 | 300 | 2 | 1 |

- **Datos ficticios reconocibles:** nombres y apellidos chilenos comunes combinados, emails `@example.com`, direcciones "Pasaje Ficticio" y códigos estables (`PER-S001`…, `TER-S001`…).
- **Relaciones válidas:** cada terreno tiene administrador y un portón común. Cada vivienda está en su terreno, con un `PROPIETARIO_ADMIN` y de 0 a 2 personas más, y las puertas de vivienda están en el terreno de su vivienda. Las autorizaciones son de residentes (portón de su terreno y puerta de su vivienda) y de trabajadores (portón de su terreno). Algunas están inactivas, vencieron el 31 de octubre o empiezan el 15 de noviembre.
- **Credenciales:** casi una por persona, con uid estable (`RFID-0001`…): 87 activas, 6 bloqueadas (una es RFID-9002 de Diego) y 4 revocadas. Las de la demo se restablecen en cada ejecución (RFID-0002 de Diego siempre queda `ACTIVA`); las masivas se crean con `get_or_create` y sin usar el generador aleatorio, así que no cambian los demás datos ni sus ids. No participan en el historial sembrado, que es por móvil.
- **Lectores:** Lector Porton principal y Lector Puerta peatonal, en TER-001. Su clave sale de `DISPOSITIVO_CLAVE_DEMO` (sección 10).
- **Historial coherente:** los intentos tienen fechas fijas entre el 1 de octubre y el 30 de noviembre de 2026 (hora de Chile). Son por móvil (`medio=movil`, `contexto_proximidad="simulada"`) y su resultado se calcula con `decidir_acceso()`, la misma regla que usa la API. Ana ve más de 25 intentos de sus terrenos y Diego tiene más de 10 propios, así que ambos historiales tienen varias páginas.
- **Idempotente:** usa `random.Random` con semilla fija y `update_or_create` sobre claves estables, así que repetirlo no cambia ningún conteo. Al final imprime una tabla de conteos y los casos de prueba con los `id` reales de los puntos de TER-001.
- **Volver a cero:** `flush` borra todos los datos (también las cuentas) y `seed_demo` los vuelve a crear:

  ```powershell
  .\.venv\Scripts\python.exe manage.py flush --noinput
  .\.venv\Scripts\python.exe manage.py seed_demo
  ```

**Desde una base anterior:** después de `git pull` hay que crear el `.env` si aún no existe (`cp .env.example .env`) y volver a ejecutar `pip install -r requirements.txt`, `migrate` y `seed_demo` (o `cargar_demo`).

Las migraciones vienen incluidas. Al modificar modelos se ejecuta `manage.py makemigrations` y luego `manage.py migrate`, y los archivos de migración se incluyen en el commit.

## 4. Cuentas y escenarios de prueba

Todas las cuentas usan la contraseña **`Demo1234!`**. Es solo para localhost: es el valor por defecto de `SEED_CLAVE_DEMO` con `DEBUG=True`. En el servidor, `SEED_CLAVE_DEMO` es obligatoria y distinta (sección 20).

| Usuario | Persona | Escenario |
| --- | --- | --- |
| `staff` | (sin persona) | `is_staff`: acceso completo a los maestros y a todo el historial. Asigna cualquier rol, es el único que asigna `PROPIETARIO_ADMIN` y el único que cambia administradores. No puede registrar intentos (403) porque no tiene persona. También entra a `/admin/` |
| `ana` | Ana Rojas (PER-001) | Administra TER-001 y TER-002: ve el historial de los puntos de sus terrenos |
| `diego` | Diego Soto (PER-002) | Residente: único `PROPIETARIO_ADMIN` de Casa 1 (TER-001); además administra TER-003 y arrienda Casa 5. Está autorizado en Porton principal y en Puerta Casa 1, **no** en Puerta peatonal. También está autorizado en el Porton de servicio, que está inactivo |
| `sofia` | Sofia Vidal (PER-005) | Sin terrenos, viviendas ni autorizaciones: listados vacíos, 403 al escribir y DENEGADO al intentar abrir |
| `tomas` | Tomas Muñoz (PER-006) | Trabajador (conserje) de TER-001 sin vivienda, autorizado en Porton principal |
| `olga` | Olga Reyes (PER-007) | Operadora de TER-001: ve las personas vinculadas a TER-001 (Ana, Diego, Carla, Pedro, Tomas y ella), el terreno, Casa 1, sus 4 puntos y su historial (46 intentos tras `seed_demo`). Crear, editar o borrar en TER-001 responde 403. No tiene credencial |

| Caso (TER-001) | Resultado de `POST /api/accesos/movil/` |
| --- | --- |
| Diego en Porton principal | 201 · `PERMITIDO` / `AUTORIZADO` |
| Diego en Puerta peatonal | 201 · `DENEGADO` / `SIN_AUTORIZACION` |
| Diego en Porton de servicio | 201 · `DENEGADO` / `ACCESO_INACTIVO` |
| Tomas en Porton principal | 201 · `PERMITIDO` / `AUTORIZADO` |
| Sofia en Porton principal | 201 · `DENEGADO` / `SIN_AUTORIZACION` |

| Escenario de la entrega 2 | Datos |
| --- | --- |
| Una persona administra varios terrenos | Ana administra TER-001 y TER-002 |
| Una persona tiene viviendas en dos terrenos | Carla Fuentes: arrendataria en Casa 1 (TER-001) y propietaria en Depto 101 (TER-003) |
| Propietario administrador con arrendatario y conviviente | Casa 1: Diego `PROPIETARIO_ADMIN`, Carla `ARRENDATARIO` y Pedro Lagos `CONVIVIENTE` |
| Administrar un terreno y arrendar en otro | Diego administra TER-003 y es arrendatario en TER-002 |
| Accesos comunes y privados | TER-001: Porton principal, Puerta peatonal y Porton de servicio (comunes) y Puerta Casa 1. TER-003: Porton El Bosque |

Los nombres de los puntos se escriben sin tilde ("Porton"), igual que en la entrega 2. Los `id` dependen de la BD: `seed_demo` imprime los reales y la colección los busca por nombre. Para vincular otra cuenta a una persona se usa Django Admin (`http://127.0.0.1:8000/admin/`, con `staff`): en Personas, campo **Usuario**.

## 5. Obtener y usar el token JWT

Toda la API exige un token, salvo las dos rutas de token. Sin token, o con uno inválido o vencido, la respuesta es **401**.

1. **Login.** `POST http://127.0.0.1:8000/api/token/` con body JSON `{"username": "diego", "password": "Demo1234!"}`. Responde 200 con `access` y `refresh`.
2. **Usar el access.** Cada petición protegida lleva el header `Authorization: Bearer <access>`.
3. **Renovar.** Cuando el access vence (30 minutos), `POST http://127.0.0.1:8000/api/token/refresh/` con `{"refresh": "<refresh>"}`. Responde 200 con un `access` nuevo. El refresh dura 1 día; después hay que volver a hacer login.

En Apidog, la colección ya hace esto: cada login guarda su token en una variable (`access`, `access_ana`, `access_diego`, `access_sofia`, `access_tomas`, `access_olga`) y las demás peticiones envían `Authorization: Bearer {{...}}`. En el archivo guardado esas variables están vacías, así que no contiene tokens.

La interfaz web de DRF en el navegador no envía el token, por lo que ahí responde 401. Las pruebas se hacen en Apidog.

## 6. Probar en Apidog

1. Ejecutar `migrate` y `seed_demo`, y dejar `runserver` abierto. La carpeta 13 necesita los datos de `seed_demo`: con solo `cargar_demo` no hay página 2.
2. En Apidog: `Settings > Import Data` (o la importación del proyecto), elegir **Postman** y subir `apidog/SmartConnect.postman_collection.json` (formato v2.1).
3. Revisar las variables importadas: `base_url` debe ser `http://127.0.0.1:8000`. Se usa el servidor local real, no una URL de Mock. Completar `usuario` con `staff` y `clave_demo` con la clave de la sección 4: las colecciones no guardan contraseñas ni tokens, y esas variables vienen vacías. El login de staff usa `{{usuario}}` y todos los logins usan `{{clave_demo}}`. Para la carpeta 15, completar `clave_dispositivo` con la clave del Lector Porton principal (sección 10; con el `.env` de ejemplo, `clave-ficticia-del-dispositivo-principal`); también viene vacía. La colección compacta `apidog/SmartConnect.presentacion.postman_collection.json` usa las mismas tres variables.
4. Ejecutar las carpetas en orden. Cada descripción indica el estado esperado (`Estado esperado: 201.`). Los scripts también comprueban los campos clave, como `resultado` y `motivo`.

La colección tiene 149 peticiones. Todos los listados vienen paginados, así que los scripts leen `results` y `count`:

| Carpeta | Qué demuestra | Estados |
| --- | --- | --- |
| 1. Autenticación JWT | Login de `staff`, renovación, 401 sin token o con clave incorrecta, y login de `ana`, `diego` y `sofia` | 200, 401 |
| 2. Personas | CRUD como staff; Ana, Sofia y Diego ven solo su propia persona | 200, 201, 400 |
| 3. Terrenos | CRUD como staff, 409 al eliminar a un administrador y reasignación del terreno a Ana | 200, 201, 400, 409 |
| 4. Viviendas | Búsqueda por `?identificador=`, CRUD como Ana, filtro `?terreno=`, identificador repetido y Sofia sin permiso | 200, 201, 400, 403 |
| 5. Puntos de acceso | CRUD como Ana, punto común y de vivienda, vivienda de otro terreno | 200, 201, 400 |
| 6. Operación | Asignaciones válidas (201), duplicado (400), sin autoridad (403), borrar al único `PROPIETARIO_ADMIN` (409) | 200, 201, 400, 403, 409 |
| 7. Permisos fuera del alcance | Terreno, vivienda y persona ajenos; cambio de administrador; Sofia ve una lista vacía | 200, 403 |
| 8. Limpieza | 409 por datos relacionados, eliminación de lo creado y 404 al consultarlo | 204, 404, 409 |
| 9. Acceso por móvil | Login de `tomas`; Ana busca los puntos de TER-001 por nombre; en `POST /api/accesos/movil/`: Diego PERMITIDO (con `medio`, `contexto_proximidad` y `motivo_descripcion`), DENEGADO `SIN_AUTORIZACION` y DENEGADO `ACCESO_INACTIVO`; Tomas (trabajador) PERMITIDO; rechazos sin token, con body vacío, con `persona` o `resultado` en el body, con un acceso inexistente y como staff sin persona; Tomas por el alias `POST /api/intentos-acceso/` y un 400 por un campo no permitido | 200, 201, 400, 401, 403, 404 |
| 10. Historial | Diego ve solo sus intentos; filtrar por la persona de Ana da una lista vacía; Ana filtra por `?resultado=denegado`, por acceso y por fechas; páginas 1 y 2; detalle propio y ajeno (403); PUT y DELETE (405); sin token | 200, 401, 403, 405 |
| 11. Consultas de lectura | Autorizaciones de Diego (sin la Puerta peatonal) y filtro `?activa=`; trabajo de Tomas; trabajadores y autorizaciones de Ana; filtro por acceso; credencial de Diego y el 403 de Ana al verla; filtros de estado; 400, 405 y 401 | 200, 400, 401, 403, 405 |
| 12. Filtros de listados | Un filtro válido y uno inválido (400) en personas, terrenos, participaciones y puntos de acceso; Diego filtra personas por Ana y Sofia filtra puntos: listas vacías | 200, 400 |
| 13. Paginación y ordenamiento | Personas en páginas 1 y 2, puntos de acceso en la página 2, una página inexistente (404), `page` con `?nombre=rojas`, terrenos con `?ordering=nombre` y `?ordering=-nombre`, `page_size=5`, el historial de Diego en orden ascendente y un campo de orden no permitido (400). Requiere `seed_demo` | 200, 400, 404 |
| 15. Acceso por UID | Con `X-Dispositivo-Clave` del Lector Porton principal: Diego (RFID-0002) y Tomas (RFID-0006) PERMITIDO; la tarjeta bloqueada de Diego (`CREDENCIAL_INACTIVA`), Sofia sin permiso y un uid desconocido DENEGADO; 401 sin clave y con el JWT de Diego; 400 con un acceso que no es el del lector; Ana ve los intentos por uid en el historial | 200, 201, 400, 401 |
| 16. Operador de terreno | Login de `olga`; ve solo TER-001, sus viviendas, sus 4 puntos, el historial de TER-001 y las personas vinculadas (sin Sofia); 403 al editar el terreno, crear un punto y borrar una vivienda | 200, 403 |
| 14. Info y errores | `GET /api/info/` sin token, nombre de dos caracteres (400) y ruta inexistente en JSON (404) | 200, 400, 404 |

Las carpetas 1 a 8 dejan los datos como estaban. Los intentos de las carpetas 9 y 15 (5 y 5) quedan registrados: el historial solo crece y no se borra.

Si la versión de Apidog no conserva los scripts o las variables al importar, se copian manualmente los tokens y los `id` de las respuestas a las variables del entorno. En los cuerpos JSON, los `id` se envían como números.

**Evidencia de la ejecución:**
- login y renovación;
- un 401 y un 403;
- un intento PERMITIDO y uno DENEGADO, con su motivo;
- el historial filtrado y paginado;
- un CRUD completo por integrante;
- un GET repetido después de reiniciar `runserver`, para demostrar persistencia.

## 7. Endpoints

### Información del proyecto

`GET /api/info/` es público (no requiere JWT), no pagina y devuelve los integrantes, la asignatura, el proyecto, una descripción breve y la versión.

| Método y ruta | Qué hace | Filtros del listado (query params) | Paginación y orden |
| --- | --- | --- | --- |
| `POST /api/token/` y `POST /api/token/refresh/` | Login y renovación del token | No es un listado | — |
| `GET, POST /api/personas/` y `GET, PUT, PATCH, DELETE /api/personas/{id}/` | CRUD de personas | `codigo` (exacto), `email` (exacto, sin mayúsculas), `nombre` (contiene, en nombres o apellidos), `con_cuenta=true\|false` | Sí (ver la tabla de paginación y ordenamiento) |
| `GET, POST /api/terrenos/` y `/api/terrenos/{id}/` | CRUD de terrenos (`administrador` es el `id` de una persona) | `codigo` (exacto), `nombre` (contiene), `administrador` (id) | Sí (ver la tabla de paginación y ordenamiento) |
| `GET, POST /api/viviendas/` y `/api/viviendas/{id}/` | CRUD de viviendas | `terreno` (id), `identificador` (exacto) | Sí (ver la tabla de paginación y ordenamiento) |
| `GET, POST /api/viviendas/{id}/participaciones/` | Ver o asignar las personas de una vivienda (sección 9) | `rol` (`PROPIETARIO_ADMIN`, `PROPIETARIO`, `ARRENDATARIO` o `CONVIVIENTE`), `activa=true\|false`, `persona` (id) | Sí (ver la tabla de paginación y ordenamiento) |
| `GET, POST /api/puntos-acceso/` y `/api/puntos-acceso/{id}/` | CRUD de puntos de acceso | `terreno` (id), `vivienda` (id), `comun=true\|false` (sin vivienda), `tipo` (`PUERTA` o `PORTON`), `activo=true\|false`, `nombre` (contiene) | Sí (ver la tabla de paginación y ordenamiento) |
| `POST /api/accesos/movil/` | Acceso por móvil: registra un intento y decide (sección 10) | No es un listado | No se pagina |
| `POST /api/intentos-acceso/` | Alias de `POST /api/accesos/movil/` (mismo código y respuestas) | No es un listado | No se pagina |
| `POST /api/accesos/uid/` | Acceso por UID desde un lector: autentica con `X-Dispositivo-Clave`, no con JWT (sección 10) | No es un listado | No se pagina |
| `GET /api/intentos-acceso/` y `GET /api/intentos-acceso/{id}/` | Historial (sección 11). Sin PUT, PATCH ni DELETE: 405 | `persona`, `acceso` y `terreno` (ids), `resultado=permitido\|denegado`, `fecha_desde` y `fecha_hasta` (`AAAA-MM-DD`) | Sí (ver la tabla de paginación y ordenamiento) |
| `GET /api/trabajadores-terreno/` y `/api/trabajadores-terreno/{id}/` | Consulta de trabajadores (solo lectura) | `terreno` (id), `persona` (id) | Sí (ver la tabla de paginación y ordenamiento) |
| `GET /api/autorizaciones-acceso/` y `/api/autorizaciones-acceso/{id}/` | Consulta de autorizaciones (solo lectura), con `vigente` | `persona`, `acceso` y `terreno` (ids), `activa=true\|false` | Sí (ver la tabla de paginación y ordenamiento) |
| `GET /api/credenciales/` y `/api/credenciales/{id}/` | Consulta de credenciales (solo lectura) | `estado` (`ACTIVA`, `BLOQUEADA` o `REVOCADA`) | Sí (ver la tabla de paginación y ordenamiento) |

### Filtros de los listados

Todos los listados aceptan filtros por query param, con las mismas reglas:
- se aplican **después** del filtro por alcance, así que nunca muestran algo que el usuario no podría ver (Diego en `/api/personas/?nombre=Ana` recibe `[]`);
- son combinables entre sí;
- un valor inválido responde **400** con un mensaje que nombra cada campo con error: un id no numérico, un booleano distinto de `true`/`false`, una opción que no existe o un texto vacío;
- los textos y las opciones no distinguen mayúsculas, salvo `codigo` e `identificador`, que son exactos;
- se combinan con `page`, `page_size` y `ordering` (sección siguiente): `count` cuenta solo los registros filtrados.

| Listado | Ejemplo |
| --- | --- |
| Personas | `/api/personas/?nombre=diego&con_cuenta=true` |
| Terrenos | `/api/terrenos/?administrador=1&nombre=conjunto` |
| Viviendas | `/api/viviendas/?terreno=1&identificador=Casa%201` |
| Participaciones de una vivienda | `/api/viviendas/1/participaciones/?rol=propietario_admin&activa=true` |
| Puntos de acceso | `/api/puntos-acceso/?terreno=1&activo=false` (solo el Porton de servicio) |
| Historial de intentos | `/api/intentos-acceso/?terreno=1&resultado=denegado&fecha_desde=2026-11-01` |
| Trabajadores | `/api/trabajadores-terreno/?terreno=1` |
| Autorizaciones | `/api/autorizaciones-acceso/?acceso=1&activa=true` |
| Credenciales | `/api/credenciales/?estado=BLOQUEADA` |

Los ids de los ejemplos son los de una BD recién sembrada con `seed_demo`: TER-001 = 1, Ana = 1, Casa 1 = 1 y Porton principal = 1.

### Paginación y ordenamiento

**Todos los listados vienen paginados**, siempre: responden `count`, `next`, `previous` y `results`, también sin `page`. La paginación es global (`DEFAULT_PAGINATION_CLASS = PaginacionEstandar`, en `config/paginacion.py`); las participaciones de una vivienda, que son un `@action`, se paginan a mano con la misma clase. Los detalles (`/api/.../{id}/`), `/api/info/` y las respuestas de las operaciones (los POST) no se paginan.

| Parámetro | Valor | Si es inválido |
| --- | --- | --- |
| `page` | Número de página; sin `page`, la primera | Página inexistente, `0` o no numérica: **404** `{"detail": "Página inválida."}` |
| `page_size` | Registros por página: 10 por defecto, **máximo 100** | Un valor mayor se recorta a 100; uno inválido (`0`, negativo o no numérico) usa 10, como hace DRF |
| `ordering` | `campo` (ascendente) o `-campo` (descendente): un solo campo de la tabla siguiente | **400** `{"ordering": "Campo no permitido. Usa: ..."}` con los campos válidos |

| Recurso | Tamaño de página | `page` y `page_size` | Campos de `ordering` | Orden predeterminado |
| --- | --- | --- | --- | --- |
| `/api/personas/` | 10 | Sí, `page_size` hasta 100 | `apellidos`, `nombres`, `codigo`, `id` | `apellidos` |
| `/api/terrenos/` | 10 | Sí, `page_size` hasta 100 | `nombre`, `codigo`, `id` | `nombre` |
| `/api/viviendas/` | 10 | Sí, `page_size` hasta 100 | `identificador`, `terreno`, `id` | `identificador` |
| `/api/viviendas/{id}/participaciones/` | 10 | Sí, `page_size` hasta 100 | `rol`, `persona`, `id` | `id` |
| `/api/puntos-acceso/` | 10 | Sí, `page_size` hasta 100 | `nombre`, `tipo`, `terreno`, `id` | `nombre` |
| `/api/intentos-acceso/` (historial) | 10 | Sí, `page_size` hasta 100 | `fecha_hora`, `resultado`, `medio`, `id` | `-fecha_hora` (del más reciente al más antiguo) |
| `/api/trabajadores-terreno/` | 10 | Sí, `page_size` hasta 100 | `funcion`, `persona`, `id` | `id` |
| `/api/autorizaciones-acceso/` | 10 | Sí, `page_size` hasta 100 | `persona`, `punto_acceso`, `id` | `id` |
| `/api/credenciales/` | 10 | Sí, `page_size` hasta 100 | `uid`, `estado`, `id` | `uid` |

Reglas:
- **Orden de aplicación:** alcance (lo que la cuenta puede ver) → filtros → orden → página. El alcance va siempre primero, así que filtrar, ordenar o pedir otra página nunca muestra algo ajeno. En las participaciones, quien no participa en la vivienda recibe 403 aunque el `ordering` también sea inválido.
- **Desempate estable por `id`:** el orden siempre termina en `id`, con el mismo signo que el campo pedido (`?ordering=-nombre` ordena por `-nombre, -id`). Dos registros con el mismo valor quedan siempre en el mismo orden, y las páginas no repiten ni saltan registros.
- `terreno`, `persona` y `punto_acceso` ordenan por el `id` del registro relacionado. Los textos se ordenan carácter por carácter (orden de SQLite): las mayúsculas van antes que las minúsculas y una inicial con tilde (`Álvarez`) queda al final.
- El filtro de orden es `OrdenamientoFilter` (`config/ordenamiento.py`), un `OrderingFilter` propio declarado en `DEFAULT_FILTER_BACKENDS`. Cada vista declara `campos_orden` y `orden_predeterminado`. Solo actúa en los listados: un `?ordering=` en un detalle no tiene efecto. Un valor vacío, con espacios o con varios campos separados por coma también responde 400.

Ejemplo, como staff con la BD sembrada: `GET /api/terrenos/?ordering=-nombre&page_size=3&page=2`

```json
{
  "count": 95,
  "next": "http://127.0.0.1:8000/api/terrenos/?ordering=-nombre&page=3&page_size=3",
  "previous": "http://127.0.0.1:8000/api/terrenos/?ordering=-nombre&page_size=3",
  "results": [
    {"id": 12, "codigo": "TER-S009", "nombre": "Condominio Los Robles 9", "direccion": "Pasaje Ficticio 190", "administrador": 48, "administrador_nombre": "Francisca Reyes Torres"},
    {"id": 70, "codigo": "TER-S067", "nombre": "Condominio Los Robles 67", "direccion": "Pasaje Ficticio 770", "administrador": 60, "administrador_nombre": "Francisca Tapia Torres"},
    {"id": 63, "codigo": "TER-S060", "nombre": "Condominio Los Robles 60", "direccion": "Pasaje Ficticio 700", "administrador": 56, "administrador_nombre": "Agustina Tapia Contreras"}
  ]
}
```

`next` y `previous` conservan `ordering` y `page_size`; `previous` apunta a la página 1, que DRF escribe sin `page`. Los nombres se comparan como texto: en orden descendente "Los Robles 9" va antes que "Los Robles 67" porque `9` > `6`. Con un campo no permitido, `GET /api/terrenos/?ordering=direccion` responde **400**:

```json
{"ordering": "Campo no permitido. Usa: nombre, codigo, id; con - delante para orden descendente, por ejemplo -nombre."}
```

### Consultas de solo lectura

Las tres rutas solo tienen listado y detalle: POST, PUT, PATCH y DELETE responden **405**. Trabajadores, autorizaciones y credenciales se gestionan por ahora desde Django Admin. Como los demás listados, vienen paginados y aceptan `ordering`.

| Ruta | Campos | Quién ve qué |
| --- | --- | --- |
| `/api/trabajadores-terreno/` | `id`, `persona`, `persona_nombre`, `terreno`, `terreno_nombre`, `funcion`, `activo` | Staff: todos. Persona: sus propios trabajos y los trabajadores de los terrenos que administra |
| `/api/autorizaciones-acceso/` | `id`, `persona`, `persona_nombre`, `punto_acceso`, `punto_acceso_nombre`, `terreno`, `activa`, `valida_desde`, `valida_hasta`, `vigente` | Staff: todas. Persona: sus propias autorizaciones y las de los puntos de los terrenos que administra |
| `/api/credenciales/` | `id`, `uid`, `persona`, `persona_nombre`, `estado` | Staff: todas. Persona: **solo las propias**; administrar un terreno no da acceso a las credenciales de otras personas |

- Una cuenta sin persona vinculada recibe listas vacías. Ver el detalle de un registro fuera del alcance responde **403**.
- Los filtros se aplican después del alcance (nunca lo amplían). Un valor inválido responde **400** e indica el campo.
- `vigente` indica si la autorización está activa y dentro de `valida_desde` / `valida_hasta` en el momento de la consulta. Se calcula con `accesos.reglas.autorizacion_vigente`, las mismas reglas 3 y 4 de `decidir_acceso` (sección 10). Que una autorización esté vigente no garantiza que el punto esté activo.

Reglas de datos:

- `Persona.nombres`, `Persona.apellidos`, `Terreno.nombre`, `Vivienda.identificador` y `PuntoAcceso.nombre` requieren al menos 3 caracteres.
- `Persona.codigo` y `Persona.email` son únicos. El identificador de la vivienda es único dentro de su terreno.
- Si un punto de acceso tiene vivienda, debe ser del mismo terreno (400). No se puede mover a otro terreno una vivienda con puntos (400).
- `PROTECT` impide eliminar varios registros y responde **409** con un mensaje que explica el motivo:
  - una persona que administra terrenos, que tiene intentos en el historial o que tiene credenciales;
  - un terreno con viviendas, puntos o trabajadores;
  - una vivienda con puntos o participaciones;
  - un punto con intentos: se desactiva con `activo=false` en vez de borrarlo.
- Eliminar una persona borra sus participaciones, trabajos y autorizaciones (`CASCADE`). No se puede eliminar (409) si es el único `PROPIETARIO_ADMIN` activo de una vivienda o si tiene intentos. Eliminar un punto borra sus autorizaciones.
- Hay una sola autorización por persona y punto, y `valida_desde` no puede ser posterior a `valida_hasta`.
- Los ids en query params deben ser números; cualquier otro valor responde 400.

## 8. Permisos por alcance

JWT identifica la cuenta. Los permisos deciden qué puede hacer según su vínculo con el terreno o la vivienda. Las clases están en `config/permissions.py`.

| Recurso | Listar | Ver detalle | Crear | Editar | Eliminar |
| --- | --- | --- | --- | --- | --- |
| Personas | La propia; el operador, también las vinculadas a su terreno | Igual que listar | Staff | Solo la propia | Staff |
| Terrenos | Los que administra, opera o donde tiene una vivienda | Igual que listar | Staff | Su administrador (sin cambiar el campo `administrador`, que es del staff) | Staff |
| Viviendas | Las de los terrenos que administra u opera, y aquellas donde participa | Igual que listar | Administrador del terreno | Administrador del terreno | Administrador del terreno |
| Puntos de acceso | Los de los terrenos que administra u opera | Igual que listar | Administrador del terreno | Administrador del terreno | Administrador del terreno |
| Participaciones | Staff o quien participa en la vivienda | — | Ver sección 9 | — | — |
| Intentos de acceso | Los propios y los de los terrenos que administra u opera | Igual que listar | Cualquier cuenta con persona | Nadie (405) | Nadie (405) |
| Trabajadores y autorizaciones | Los propios y los de los terrenos que administra | Igual que listar | Nadie (405) | Nadie (405) | Nadie (405) |
| Credenciales | Solo las propias | Igual que listar | Nadie (405) | Nadie (405) | Nadie (405) |

- `is_staff` tiene acceso completo a los maestros y a todo el historial.
- Sin token: **401**. Con token, pero fuera del alcance: **403** con un `detail` que explica el motivo.
- Los listados se filtran en `get_queryset`. Los filtros por query param se aplican después del alcance, así que nunca lo amplían.
- Al ver, editar o eliminar un registro existente fuera del alcance, la respuesta es 403 (no 404).
- Una cuenta sin persona vinculada recibe listados vacíos y 403 al escribir.

**Operador de terreno.** `OperadorTerreno` (app `terrenos`) vincula a una persona con un terreno que opera, por ejemplo conserjería o guardia: `persona`, `terreno` (`PROTECT`), `activo` y una sola fila por persona y terreno. Se gestiona en Django Admin.
- Un operador **activo** consulta (GET de lista y detalle):
  - las personas vinculadas al terreno: su administrador, quienes tienen una participación activa en sus viviendas, sus trabajadores activos y sus operadores activos;
  - el terreno, sus viviendas y sus puntos de acceso;
  - el historial de esos puntos, de cualquier persona y medio.
- **No puede crear, editar ni borrar** nada de ese terreno: **403**, con el mensaje "Como operador de este terreno solo puedes consultar...". Sí puede editar su propia persona, como cualquier cuenta.
- No amplía otras consultas: trabajadores, autorizaciones, credenciales y participaciones siguen con sus reglas.
- Está integrado en las funciones de alcance de `config/permissions.py` (`filtrar_personas`, `filtrar_terrenos`, `filtrar_viviendas`, `filtrar_puntos_acceso` y `filtrar_intentos`) y en los permisos de detalle, así que filtros, orden y paginación lo respetan.
- Con `activo=false` vuelve al alcance de una cuenta normal.

## 9. Operación del negocio: asignar una persona a una vivienda

`POST /api/viviendas/{id}/participaciones/` con `{"persona": <id>, "rol": "<ROL>"}`. Roles: `PROPIETARIO_ADMIN`, `PROPIETARIO`, `ARRENDATARIO` y `CONVIVIENTE`.

| Regla | Respuesta si no se cumple |
| --- | --- |
| `PROPIETARIO_ADMIN` solo lo asigna el staff | 403 |
| Los demás roles los asigna el staff o el `PROPIETARIO_ADMIN` activo de **esa** vivienda; el administrador del terreno no tiene esa autoridad | 403 |
| Una persona tiene una sola participación por vivienda | 400 |
| La persona debe existir y el rol debe ser válido | 400 |
| No se elimina a la persona que es el único `PROPIETARIO_ADMIN` activo de una vivienda | 409 |

Las reglas se comprueban antes de guardar: primero la autoridad (403), luego los datos y el duplicado (400) y, solo entonces, se guarda (201). Ningún rechazo modifica la BD.

Supuestos:
- el staff nombra al primer `PROPIETARIO_ADMIN`;
- `PROPIETARIO_ADMIN` incluye la condición de propietario;
- por ahora, cambiar el rol o desactivar una participación se hace desde Django Admin.

## 10. Control de accesos: medios, `POST /api/accesos/movil/` y `POST /api/accesos/uid/`

Cada intento registra su **medio**:

| Medio (`medio`) | Quién lo envía | Ruta | Estado |
| --- | --- | --- | --- |
| `movil` | La app, con el JWT de la persona | `POST /api/accesos/movil/` (alias: `POST /api/intentos-acceso/`) | Implementado |
| `uid` | Un lector de tarjetas o llaveros (`Dispositivo`), con su clave | `POST /api/accesos/uid/` | Implementado |
| `qr` | — | — | Reservado: no hay ruta que lo registre |

Los intentos anteriores se migraron: `APP` pasó a `movil` y `RFID` a `uid` (migración `accesos/0006_medios_y_estados`).

### Acceso por móvil

Simula que una persona pide abrir un punto de acceso desde la app. El cliente envía **solo** el punto; el servidor calcula todo lo demás. La ruta oficial es `POST /api/accesos/movil/`. `POST /api/intentos-acceso/` queda como **alias** y delega en el mismo código (`accesos/operaciones.py`), así que responde lo mismo. `GET /api/intentos-acceso/` sigue siendo el historial (sección 11).

```http
POST /api/accesos/movil/
Authorization: Bearer <access de diego>
Content-Type: application/json

{"acceso": 1}
```

```json
{
  "id": 301,
  "acceso": 1,
  "acceso_nombre": "Porton principal",
  "terreno": 1,
  "persona": 2,
  "persona_nombre": "Diego Soto",
  "medio": "movil",
  "credencial": null,
  "fecha_hora": "2026-12-09T20:06:39.846015-03:00",
  "resultado": "PERMITIDO",
  "motivo": "AUTORIZADO",
  "motivo_descripcion": "Autorización vigente",
  "contexto_proximidad": "simulada"
}
```

`motivo_descripcion` es el texto legible del motivo, y `contexto_proximidad` vale `"simulada"` porque la app no informa una proximidad real. Los demás campos son los de siempre.

Las respuestas se revisan en este orden:

| Respuesta | Cuándo | ¿Se guarda? |
| --- | --- | --- |
| **401** | Sin token o con un token inválido o vencido | No |
| **403** | La cuenta no está vinculada a una persona (incluido un staff sin persona) | No |
| **400** | El body no es un objeto JSON, falta `acceso` o no es un entero, o el body trae **cualquier otro campo**. Si son campos que calcula el servidor (`persona`, `resultado`, `motivo`, `fecha_hora`, `medio`, `credencial`, `uid_recibido`, `estado_dispositivo` o `contexto_proximidad`), el mensaje dice "Estos campos los calcula el servidor"; si no, "Campos no permitidos" | No |
| **404** | El punto de acceso no existe | No |
| **201** | La petición es válida, **también si el resultado es DENEGADO**: el intento queda en el historial | Sí: la persona de la cuenta, el punto, `medio=movil`, `contexto_proximidad="simulada"`, la fecha y hora del servidor, el resultado y el motivo. `credencial`, `uid_recibido` y `estado_dispositivo` quedan en `null` |

Ejemplo de 400: `{"acceso": 1, "persona": 3, "uid": "x"}` responde `{"detail": "Estos campos los calcula el servidor: persona. Campos no permitidos: uid. Envía solo \"acceso\"."}`.

### Regla de decisión

La decisión la toma `decidir_acceso(persona, punto, ahora)` en `accesos/reglas.py`. Las reglas se revisan en este orden y gana la primera que deniega:

| Orden | Condición | Resultado | Motivo | `motivo_descripcion` |
| --- | --- | --- | --- | --- |
| 1 | El punto está inactivo | DENEGADO | `ACCESO_INACTIVO` | Acceso inactivo |
| 2 | La persona no tiene autorización para ese punto | DENEGADO | `SIN_AUTORIZACION` | Sin autorización para este acceso |
| 3 | La autorización tiene `activa=false` | DENEGADO | `AUTORIZACION_INACTIVA` | Autorización inactiva |
| 4 | La fecha está fuera de `valida_desde` / `valida_hasta` (una fecha vacía no limita) | DENEGADO | `AUTORIZACION_FUERA_DE_VIGENCIA` | Autorización fuera de su vigencia |
| 5 | En otro caso | PERMITIDO | `AUTORIZADO` | Autorización vigente |

Los motivos `CREDENCIAL_DESCONOCIDA` ("Credencial desconocida") y `CREDENCIAL_INACTIVA` ("Credencial bloqueada o revocada") son del medio `uid` (sección siguiente).

Vivir en una vivienda o trabajar en un terreno no basta para abrir: lo que cuenta es la autorización del punto. Por eso Tomas (trabajador sin vivienda) entra por el Porton principal y Diego (residente) no entra por la Puerta peatonal.

**Un PERMITIDO es una apertura simulada:** registra que las reglas autorizan el acceso, pero no confirma que un dispositivo físico haya abierto la puerta.

**Credenciales.** `Credencial` guarda el uid de la tarjeta o llavero, su persona y su estado: `ACTIVA`, `BLOQUEADA` (temporal, por ejemplo una tarjeta extraviada) o `REVOCADA` (definitiva). Las credenciales `SUSPENDIDA` de la versión anterior pasaron a `BLOQUEADA`. Solo una credencial `ACTIVA` puede abrir.

### Acceso por UID (lector)

Un lector instalado en un punto de acceso lee la tarjeta o llavero y envía su uid. El lector es un **`Dispositivo`** (`accesos/models.py`) y no usa JWT: se autentica con su propia clave.

```http
POST /api/accesos/uid/
X-Dispositivo-Clave: <clave del lector>
Content-Type: application/json

{"uid": "RFID-9002"}
```

```json
{
  "id": 301,
  "acceso": 1,
  "acceso_nombre": "Porton principal",
  "terreno": 1,
  "persona": 2,
  "persona_nombre": "Diego Soto",
  "medio": "uid",
  "credencial": 7,
  "fecha_hora": "2026-12-09T20:10:40.193730-03:00",
  "resultado": "DENEGADO",
  "motivo": "CREDENCIAL_INACTIVA",
  "motivo_descripcion": "Credencial bloqueada o revocada",
  "contexto_proximidad": null,
  "uid_recibido": "RFID-9002",
  "estado_dispositivo": "simulado"
}
```

**Autenticación del dispositivo** (`DispositivoAuthentication`, en `accesos/autenticacion.py`):
- El header `X-Dispositivo-Clave` trae la clave. Se calcula su hash y se busca el dispositivo con ese hash; la clave nunca se guarda ni se compara en texto plano.
- Sin header, con una clave que no corresponde a ningún dispositivo o con un dispositivo inactivo: **401** JSON.
- Es la única autenticación de esta ruta: un JWT (de un residente o del staff) responde 401. Y la clave del lector tampoco sirve en las rutas con JWT.

**El punto es el del dispositivo.** El body puede traer `"acceso"`, pero debe ser el punto del lector; si no coincide, **400**. Cualquier otro campo, un `uid` vacío o de más de 64 caracteres, o un body que no es objeto también responden **400**, y ninguno de esos rechazos guarda nada.

**Decisión** (`registrar_acceso_uid` y `decidir_por_credencial`, en `accesos/operaciones.py`). Gana la primera regla que aplica:

| Orden | Condición | Resultado | Motivo | `persona` |
| --- | --- | --- | --- | --- |
| 1 | Ninguna credencial tiene ese uid | DENEGADO | `CREDENCIAL_DESCONOCIDA` | `null` |
| 2 | La credencial está `BLOQUEADA` o `REVOCADA` | DENEGADO | `CREDENCIAL_INACTIVA` | El titular |
| 3 | La credencial está `ACTIVA` | `decidir_acceso(titular, punto)`: las reglas de la tabla anterior | Según esas reglas | El titular |

Todos responden **201** y quedan en el historial con `medio=uid`, `credencial`, `persona`, `uid_recibido` (el uid tal como llegó) y `estado_dispositivo="simulado"`: igual que en el móvil, la apertura es simulada.

**Dispositivos.** Tienen `nombre` (mínimo 3 caracteres), `punto_acceso` (`PROTECT`: no se elimina un punto con lectores), `clave_hash`, `mac` (opcional, única, formato `AA:BB:CC:DD:EE:FF`), `activo` y `creado_en`.
- `clave_hash` es un HMAC-SHA256 de la clave con la `SECRET_KEY`. Es determinista, así que el lector se encuentra por un índice único sin revisar uno por uno. Sin la `SECRET_KEY` no sirve para probar claves. Cambiar la `SECRET_KEY` invalida todas las claves de los lectores.
- Se gestionan en Django Admin. Al crear un dispositivo se genera una clave aleatoria, que se muestra **una sola vez**. La acción **"Generar nueva clave"** reemplaza la clave de los seleccionados (la anterior deja de servir) y también la muestra una sola vez.

**Lectores de la demo** (`cargar_demo`, en TER-001):

| Dispositivo | Punto | Clave |
| --- | --- | --- |
| Lector Porton principal | Porton principal | `DISPOSITIVO_CLAVE_DEMO` + `-principal` |
| Lector Puerta peatonal | Puerta peatonal | `DISPOSITIVO_CLAVE_DEMO` + `-peatonal` |

- Cada lector necesita una clave distinta, porque la clave identifica al dispositivo. Por eso se agrega el sufijo. Con el `.env` de `.env.example`, la clave del portón es `clave-ficticia-del-dispositivo-principal`. El comando no imprime esas claves.
- Si `DISPOSITIVO_CLAVE_DEMO` está vacía, `cargar_demo` genera una clave aleatoria al **crear** cada lector y la muestra una vez en la terminal. Las ejecuciones siguientes la conservan y no la vuelven a mostrar. Si se pierde, se genera otra en el admin.

| Caso en el Lector Porton principal | Resultado |
| --- | --- |
| `RFID-0002` (Diego, activa, autorizado) | 201 · `PERMITIDO` / `AUTORIZADO` |
| `RFID-0006` (Tomas, trabajador sin vivienda) | 201 · `PERMITIDO` / `AUTORIZADO` |
| `RFID-9002` (tarjeta anterior de Diego, `BLOQUEADA`) | 201 · `DENEGADO` / `CREDENCIAL_INACTIVA`, con Diego como persona |
| `RFID-0005` (Sofia, activa, sin autorización) | 201 · `DENEGADO` / `SIN_AUTORIZACION` |
| Un uid que no existe | 201 · `DENEGADO` / `CREDENCIAL_DESCONOCIDA`, `persona: null` |
| Sin `X-Dispositivo-Clave`, o con el JWT de Diego | 401 |
| `{"uid": "RFID-0002", "acceso": <id de Puerta peatonal>}` | 400 |

## 11. Historial: `GET /api/intentos-acceso/`

**Quién ve qué.** El alcance se aplica siempre antes de los filtros:

| Cuenta | Ve |
| --- | --- |
| `is_staff` | Todos los intentos |
| Persona vinculada | Sus propios intentos y los de los puntos de los terrenos que **administra** (`Terreno.administrador`) |
| `PROPIETARIO_ADMIN` de una vivienda | Solo sus propios intentos: ser `PROPIETARIO_ADMIN` de una vivienda no da acceso al historial del terreno ni al de otros residentes |
| Cuenta sin persona | Lista vacía |

`GET /api/intentos-acceso/{id}/` de un intento fuera del alcance responde **403**, igual que el resto del proyecto. PUT, PATCH y DELETE responden **405** para todos: el historial no se edita ni se borra. En Django Admin también es de solo lectura.

**Filtros.** Son combinables y siempre se aplican dentro del alcance: filtrar por otra persona no muestra intentos ajenos, sino una lista vacía.

| Parámetro | Valor | Ejemplo |
| --- | --- | --- |
| `persona` | id de persona | `/api/intentos-acceso/?persona=2` |
| `acceso` | id del punto de acceso | `/api/intentos-acceso/?acceso=1` |
| `terreno` | id del terreno del punto | `/api/intentos-acceso/?terreno=1` |
| `resultado` | `permitido` o `denegado` (sin distinguir mayúsculas) | `/api/intentos-acceso/?resultado=denegado` |
| `fecha_desde`, `fecha_hasta` | `AAAA-MM-DD`; incluyen el día completo en hora de Chile (`America/Santiago`) | `/api/intentos-acceso/?fecha_desde=2026-11-01&fecha_hasta=2026-11-30` |

Ejemplo combinado: `/api/intentos-acceso/?terreno=1&resultado=denegado&fecha_desde=2026-11-01&page=2`. Un valor inválido, o una `fecha_desde` posterior a `fecha_hasta`, responde **400** indicando el campo y el motivo.

**Orden y paginación.** Por defecto, del más reciente al más antiguo (`-fecha_hora`), con desempate por `-id`. `?ordering=` acepta `fecha_hora`, `resultado`, `medio` e `id`, con o sin `-`. Páginas de 10 con `?page=N` (y `?page_size=` hasta 100), igual que todos los listados (sección 7):

```json
{"count": 46, "next": "http://127.0.0.1:8000/api/intentos-acceso/?page=2", "previous": null, "results": [ ... ]}
```

Ejemplo: `/api/intentos-acceso/?resultado=denegado&ordering=fecha_hora&page_size=5&page=2` muestra, dentro del alcance, los denegados del más antiguo al más reciente, de a 5.

## 12. Diagrama ER

El diagrama completo está en [`er/`](er/): [PNG](er/diagrama_er_v1.png), [SVG ampliable](er/diagrama_er_v1.svg), la fuente [DOT](er/diagrama_er_v1.dot) y el [archivo de draw.io](er/SmartConnect_ER_v1.drawio) con dos pestañas, **ER v1 completo** y **BD inicial implementada**.
- Todas las tablas del diagrama están implementadas y van en azul, incluida CREDENCIAL.
- INTENTO_ACCESO guarda el `medio` (`uid`, `movil` o `qr`). Por móvil, `contexto_proximidad` vale `"simulada"` y `credencial_id`, `uid_recibido` y `estado_dispositivo` quedan en `null`. Por uid, se llenan `credencial_id` (o `null` si el uid es desconocido), `uid_recibido` y `estado_dispositivo`.
- DISPOSITIVO (el lector), OPERADOR_TERRENO, INVITACION y REGISTRO_DURACION están en la fuente [DOT](er/diagrama_er_v1.dot) y en el diagrama Mermaid de abajo. El PNG, el SVG y el archivo de draw.io todavía no los muestran: Graphviz no está instalado en la máquina donde se hizo el cambio, así que hay que regenerarlos con los comandos del final de esta sección.
- INTENTO_ACCESO por `qr` guarda `invitacion_id`, `invitado_nombre` y `solicitante_id`, con `persona_id` en `null` (el invitado no es una persona registrada). Nunca guarda el código QR.

![Diagrama ER](er/diagrama_er_v1.png)

Notación pata de gallo: `||` exactamente uno, `|o` cero o uno y `o<` cero o varios. Los atributos se escriben como `nombre: tipo` con `PK`, `FK`, `UK` y `null`.

**USUARIO y PERSONA.** `USUARIO` es la cuenta de login (la tabla `auth_user` de Django). `PERSONA` es el dominio. Se unen con cero o uno en ambos lados: una persona puede no tener cuenta (un hijo que solo usa su tarjeta) y una cuenta puede no tener persona (staff). El rol no está en `USUARIO`, sino en `PARTICIPACION_VIVIENDA`, porque una persona puede tener roles distintos en viviendas distintas.

**Control de accesos.**
- `TRABAJADOR_TERRENO` vincula a quien trabaja en un terreno sin vivir en él.
- `AUTORIZACION_ACCESO` indica quién puede usar qué punto, y desde y hasta cuándo.
- `INTENTO_ACCESO` es el historial. Usa `PROTECT` hacia la persona y el punto, para que borrar uno de ellos no borre los intentos. `persona_id` admite `null`, reservado para un uid desconocido (`CREDENCIAL_DESCONOCIDA`).
- `CREDENCIAL` es la tarjeta o llavero de una persona, con estado `ACTIVA`, `BLOQUEADA` o `REVOCADA`. Usa `PROTECT` hacia la persona, y el intento la referencia con `PROTECT` y `null`.

Modelo de datos:

```mermaid
erDiagram
    USUARIO |o--o| PERSONA : identifica
    PERSONA ||--o{ TERRENO : administra
    TERRENO ||--o{ VIVIENDA : contiene
    PERSONA ||--o{ PARTICIPACION_VIVIENDA : participa
    VIVIENDA ||--o{ PARTICIPACION_VIVIENDA : tiene
    PERSONA ||--o{ TRABAJADOR_TERRENO : trabaja
    TERRENO ||--o{ TRABAJADOR_TERRENO : emplea
    TERRENO ||--o{ PUNTO_ACCESO : contiene
    VIVIENDA |o--o{ PUNTO_ACCESO : vincula_opcionalmente
    PERSONA ||--o{ AUTORIZACION_ACCESO : recibe
    PUNTO_ACCESO ||--o{ AUTORIZACION_ACCESO : habilita
    PUNTO_ACCESO ||--o{ INTENTO_ACCESO : registra
    PERSONA |o--o{ INTENTO_ACCESO : identificada
    PERSONA ||--o{ CREDENCIAL : posee
    PERSONA ||--o{ OPERADOR_TERRENO : opera
    TERRENO ||--o{ OPERADOR_TERRENO : es_operado
    CREDENCIAL |o--o{ INTENTO_ACCESO : utilizada
    PUNTO_ACCESO ||--o{ DISPOSITIVO : tiene_lector
    PERSONA ||--o{ INVITACION : solicita
    PUNTO_ACCESO ||--o{ INVITACION : admite_invitado
    USUARIO |o--o{ INVITACION : revoca
    INVITACION |o--o{ INTENTO_ACCESO : canjeada
    PERSONA |o--o{ INTENTO_ACCESO : invita
    TERRENO ||--o{ REGISTRO_DURACION : audita
    INVITACION |o--o{ REGISTRO_DURACION : ajustada
    USUARIO ||--o{ REGISTRO_DURACION : cambia

    USUARIO {
        int id PK
        string username UK
        string password "hash"
        boolean is_staff
        boolean is_active
    }
    PERSONA {
        int id PK
        string codigo UK
        string nombres
        string apellidos
        string email UK
        int usuario_id FK, UK "null"
    }
    TERRENO {
        int id PK
        string codigo UK
        string nombre
        string direccion
        int administrador_id FK
        int duracion_invitacion_minutos "1 a 1440, 30 por defecto"
    }
    VIVIENDA {
        int id PK
        int terreno_id FK
        string identificador
        string tipo
    }
    PARTICIPACION_VIVIENDA {
        int id PK
        int persona_id FK
        int vivienda_id FK
        string rol
        boolean activa
    }
    OPERADOR_TERRENO {
        int id PK
        int persona_id FK
        int terreno_id FK
        boolean activo
    }
    TRABAJADOR_TERRENO {
        int id PK
        int persona_id FK
        int terreno_id FK
        string funcion
        boolean activo
    }
    PUNTO_ACCESO {
        int id PK
        int terreno_id FK
        int vivienda_id FK "null"
        string nombre
        string tipo
        boolean activo
    }
    AUTORIZACION_ACCESO {
        int id PK
        int persona_id FK
        int punto_acceso_id FK
        boolean activa
        datetime valida_desde "null"
        datetime valida_hasta "null"
    }
    CREDENCIAL {
        int id PK
        string uid UK
        int persona_id FK
        string estado
    }
    DISPOSITIVO {
        int id PK
        string nombre
        int punto_acceso_id FK
        string clave_hash UK "HMAC-SHA256"
        string mac UK "null"
        boolean activo
        datetime creado_en
    }
    INTENTO_ACCESO {
        int id PK
        int punto_acceso_id FK
        int persona_id FK "null"
        string medio
        datetime fecha_hora
        string resultado
        string motivo
        int credencial_id FK "null"
        string uid_recibido "null"
        string estado_dispositivo "null"
        string contexto_proximidad "null"
        int invitacion_id FK "null"
        string invitado_nombre "null"
        int solicitante_id FK "null"
    }
    INVITACION {
        int id PK
        int solicitante_id FK
        string nombre_invitado
        int punto_acceso_id FK
        string codigo UK "secreto, no va al historial"
        datetime emitida_en
        int duracion_minutos
        datetime vence_en
        string estado
        datetime utilizada_en "null"
        datetime revocada_en "null"
        int revocada_por_id FK "null"
    }
    REGISTRO_DURACION {
        int id PK
        int terreno_id FK
        int invitacion_id FK "null"
        int usuario_id FK
        int valor_anterior
        int valor_nuevo
        datetime fecha
    }
```

| Relación | Cardinalidad | Justificación |
| --- | --- | --- |
| Usuario identifica a Persona | 0..1 en ambos lados | Una persona puede no tener cuenta y una cuenta puede no tener persona (staff) |
| Persona administra Terreno | Persona 0..N terrenos; Terreno exactamente 1 administrador | Cada terreno exige un responsable |
| Terreno contiene Vivienda | Terreno 0..N viviendas; Vivienda exactamente 1 terreno | Se puede registrar el terreno antes de sus viviendas |
| Persona participa en Vivienda | M:N mediante ParticipacionVivienda | El rol depende de la vivienda |
| Persona trabaja en Terreno | M:N mediante TrabajadorTerreno | Un trabajador puede estar en varios terrenos, sin vivienda |
| Persona opera Terreno | M:N mediante OperadorTerreno | Una persona puede operar varios terrenos; una fila por persona y terreno |
| Terreno contiene PuntoAcceso | Terreno 0..N puntos; PuntoAcceso exactamente 1 terreno | Cada acceso pertenece a un terreno |
| Vivienda vincula PuntoAcceso | Vivienda 0..N puntos; PuntoAcceso 0..1 vivienda | Los accesos comunes no tienen vivienda |
| Persona autorizada en PuntoAcceso | M:N mediante AutorizacionAcceso | Una autorización por persona y punto, con vigencia opcional |
| PuntoAcceso registra IntentoAcceso | PuntoAcceso 0..N intentos; Intento exactamente 1 punto | Todo intento ocurre en un punto |
| Persona identificada en IntentoAcceso | Persona 0..N intentos; Intento 0..1 persona | `null` queda para credenciales desconocidas |
| Persona posee Credencial | Persona 0..N credenciales; Credencial exactamente 1 persona | Una persona puede tener varias tarjetas (por ejemplo, una nueva tras perder otra) |
| Credencial utilizada en IntentoAcceso | Credencial 0..N intentos; Intento 0..1 credencial | Los intentos por móvil no usan credencial |
| PuntoAcceso tiene Dispositivo | PuntoAcceso 0..N lectores; Dispositivo exactamente 1 punto | El lector decide en su punto; `PROTECT` impide borrar un punto con lectores |
| Persona solicita Invitacion | Persona 0..N invitaciones; Invitacion exactamente 1 solicitante | `PROTECT`: no se borra a quien invitó mientras existan sus invitaciones |
| PuntoAcceso admite Invitacion | PuntoAcceso 0..N invitaciones; Invitacion exactamente 1 punto | La invitación solo sirve en el acceso para el que se emitió |
| Usuario revoca Invitacion | Usuario 0..N; Invitacion 0..1 revocador | Queda quién revocó, solo si fue revocada |
| Invitacion canjeada en IntentoAcceso | Invitacion 0..N intentos; Intento 0..1 invitación | Se registran el canje válido y los reintentos rechazados; un código desconocido no tiene invitación |
| Persona invita en IntentoAcceso | Persona 0..N; Intento 0..1 solicitante | Copia del solicitante para que vea en su historial los ingresos de sus invitados |
| Terreno audita RegistroDuracion | Terreno 0..N registros; Registro exactamente 1 terreno | Todo cambio de duración pertenece a un terreno |
| Invitacion ajustada en RegistroDuracion | Invitacion 0..N; Registro 0..1 invitación | `null` cuando lo que cambió es la duración predeterminada del terreno |
| Usuario cambia RegistroDuracion | Usuario 0..N; Registro exactamente 1 usuario | Auditoría: quién cambió el valor |

Para regenerar las imágenes desde el DOT se necesita Graphviz (`dot`):

```powershell
dot -Tpng -Gdpi=225 er/diagrama_er_v1.dot -o er/diagrama_er_v1.png
dot -Tsvg er/diagrama_er_v1.dot -o er/diagrama_er_v1.svg
.\.venv\Scripts\python.exe er/limpiar_svg.py er/diagrama_er_v1.svg
```

El último paso quita del SVG las etiquetas transparentes de las relaciones, que solo sirven para distribuir el diagrama.

## 13. Cómo está organizado el código

```text
petición → config/urls.py → views.py → config/permissions.py → serializers.py → models.py → SQLite
```

| Archivo | Qué contiene |
| --- | --- |
| `config/settings.py` | Lee la configuración del entorno y del `.env` (DEBUG, SECRET_KEY, hosts, base de datos, HTTPS); apps instaladas, whitenoise, zona horaria `America/Santiago`, JWT |
| `config/urls.py` | Rutas de token, `api/info/`, `api/accesos/movil/`, `api/accesos/uid/` y registro de los recursos en `DefaultRouter` (incluido `intentos-acceso`) |
| `config/permissions.py` | Clases de permiso por alcance y filtros de listados (también `filtrar_intentos`) |
| `config/mixins.py` | Respuesta 409 cuando `PROTECT` impide eliminar, con un mensaje según qué bloquea el borrado |
| `config/filtros.py` | Lectura de ids en query params |
| `config/paginacion.py` | `PaginacionEstandar`: paginación global de todos los listados |
| `config/ordenamiento.py` | `OrdenamientoFilter` y `ordenar()`: `?ordering=` con campos declarados y desempate por `id` |
| `personas/` | Persona y su cuenta; comandos `cargar_demo`, `seed_demo` y `verificar_despliegue` |
| `terrenos/` | Terreno, TrabajadorTerreno (con su consulta de solo lectura) y OperadorTerreno |
| `viviendas/` | Vivienda, ParticipacionVivienda y la operación `participaciones` |
| `accesos/models.py` | PuntoAcceso, AutorizacionAcceso, Credencial, IntentoAcceso y Dispositivo |
| `accesos/reglas.py` | `decidir_acceso()`: la regla que usan la API y las semillas |
| `accesos/operaciones.py` | `registrar_acceso_movil()` y `registrar_acceso_uid()`: validación del body y registro del intento por móvil (ruta oficial y alias) y por uid |
| `accesos/autenticacion.py` | `DispositivoAuthentication`: el header `X-Dispositivo-Clave` de los lectores |
| `accesos/historial.py` | Filtros del historial |
| `accesos/views.py` | CRUD de puntos, `AccesoMovilView`, `AccesoUidView`, `IntentoAccesoViewSet` (historial y alias) y las consultas de autorizaciones y credenciales |
| `*/tests.py`, `*/test_*.py` y `config/pruebas.py` | Pruebas automáticas y escenarios comunes |
| `.env.example` | Todas las variables de entorno, con valores ficticios y comentarios |
| `despliegue/` | Servicio systemd de gunicorn, sitio nginx y [guía de AWS](despliegue/GUIA_AWS.md) |

## 14. Pruebas automáticas

En otra terminal, desde la carpeta de `manage.py`:

```powershell
.\.venv\Scripts\python.exe manage.py check
.\.venv\Scripts\python.exe manage.py test
```

Los 206 tests usan una BD de prueba separada y cubren:

- La colección de Apidog completa: 140 peticiones (también con `X-Dispositivo-Clave`), en orden y con login JWT real sobre `seed_demo`, comprobando también `resultado` y `motivo`. Cada rechazo se comprueba sin cambios en la BD; los maestros quedan como estaban y el historial solo crece.
- Login, renovación, 401, 403 por alcance y las reglas de la entrega 2.
- `decidir_acceso()`, regla por regla y en su orden.
- `POST /api/accesos/movil/` y su alias `POST /api/intentos-acceso/` (las mismas pruebas sobre las dos rutas), comprobando lo guardado (`medio=movil`, `contexto_proximidad="simulada"`, `motivo_descripcion`) o que no se guardó nada:
  - residente autorizado y sin autorización;
  - trabajador sin vivienda;
  - autorización inactiva y fuera de vigencia;
  - punto inactivo;
  - 404, 400 (sin `acceso`, no entero, body que no es objeto, campos calculados o cualquier otro campo), 401 y 403 sin persona (antes que el 400);
  - un login JWT real y 405 con GET en la ruta de la operación.
- El historial:
  - alcance de residente, administradora y `PROPIETARIO_ADMIN`;
  - cada filtro y sus combinaciones, y fechas inválidas (400);
  - orden con desempate y páginas de 10;
  - 403 en el detalle ajeno, 401 y 405.
- El 409 al borrar personas o puntos con historial, y el admin de intentos de solo lectura.
- `cargar_demo` y `seed_demo`: volumen (~100 por tabla maestra), segunda ejecución sin cambios (credenciales incluidas), relaciones válidas, cada intento sembrado coherente con `decidir_acceso()` y los números de la demo sin cambios (300 intentos, 46 de Ana y 31 de Diego).
- Paginación y ordenamiento en todos los listados: siempre paginados (también las participaciones), dos páginas sin repetir ni saltar ids, `page_size` y su máximo de 100, 404 JSON con una página inválida, orden predeterminado de cada recurso, ascendente y descendente en cada campo, desempate por `id`, 400 con un campo de orden inválido y el alcance respetado con filtros, orden y página a la vez.
- Filtros de personas, terrenos, participaciones y puntos de acceso: cada filtro, combinaciones, 400 por tipo de valor inválido y que no amplían el alcance.
- Operador de terreno: ve las personas vinculadas, el terreno, sus viviendas, sus puntos y su historial, y nada de otros terrenos; filtros, orden y página no amplían el alcance; 403 sin cambios en la BD al crear, editar o borrar; un operador inactivo vuelve al alcance normal; administrar otro terreno no le permite escribir en el que opera; la restricción única, el 409 del terreno y la cuenta `olga`.
- Consultas de solo lectura: alcance de Diego, Tomas, Ana, staff y una cuenta sin persona; Ana recibe 403 al ver la credencial de Diego; `vigente` coincide con `decidir_acceso`; filtros, 400, 401 y 405.
- Credenciales: 400 si el POST por móvil trae `credencial` o `uid_recibido` (u otro campo del lector), 409 al borrar una persona con credenciales y el filtro `?estado=BLOQUEADA`.
- `POST /api/accesos/uid/`: permitido con credencial activa y titular autorizado (también Tomas, trabajador sin vivienda); denegado por credencial bloqueada o revocada (con su titular), por titular sin permiso y por uid desconocido (sin persona); las reglas del punto y de la autorización siguen valiendo; 401 sin clave, con clave inválida, con un lector inactivo o con un JWT real de residente o staff; 400 con un acceso que no es el del lector o con un body inválido; la clave guardada solo como hash; la acción del admin; y los lectores de la demo con y sin `DISPOSITIVO_CLAVE_DEMO`.
- Migración de datos `0006_medios_y_estados`: `APP`→`movil`, `RFID`→`uid` y `SUSPENDIDA`→`BLOQUEADA`, con vuelta atrás.
- Despliegue: con `DEBUG=False` y `ALLOWED_HOSTS` configurado, `/api/info/` responde 200 por HTTPS, una ruta inexistente 404 JSON, una protegida 401, HTTP redirige a HTTPS y un host ajeno recibe 400; `settings.py` lee cada variable del entorno y no arranca sin `SECRET_KEY`; `cargar_demo` exige `SEED_CLAVE_DEMO` en producción; `verificar_despliegue` no muestra secretos.

## 15. Checklist

**Evaluación 4:**

- [x] Operador de terreno (`OperadorTerreno`) integrado en el alcance: consulta sin modificar; cuenta de demo `olga` en TER-001.
- [x] Acceso por UID: modelo `Dispositivo` con clave hasheada, `X-Dispositivo-Clave` (401 sin ella o con JWT) y `POST /api/accesos/uid/` con credencial desconocida, inactiva o la regla de siempre.
- [x] Medios `uid`, `movil` y `qr` con migración de datos; `POST /api/accesos/movil/` (alias `POST /api/intentos-acceso/`) con `motivo_descripcion`.
- [x] Paginación obligatoria en todos los listados (`page`, `page_size` hasta 100) y `?ordering=` con campos declarados, desempate por `id` y orden predeterminado por recurso.

**Clase 4:**

- [x] Comando de semillas `seed_demo`: ~100 registros por tabla maestra, datos ficticios reconocibles, relaciones válidas, determinista e idempotente.
- [x] Escenarios de prueba: residente autorizado, residente sin permiso para un acceso, trabajador sin vivienda, usuario sin autorización y acceso inactivo.
- [x] Operación `POST /api/intentos-acceso/`: el servidor calcula persona, fecha, resultado y motivo; responde 201 también para DENEGADO, y 400, 401, 403 y 404 sin guardar nada.
- [x] Reglas de decisión en una función reutilizable (`decidir_acceso`) que usan la API y las semillas.
- [x] Historial con alcance por persona y por administrador, filtros, orden y paginación; 403 en el detalle ajeno y 405 al editar o borrar.
- [x] El historial no se pierde: `PROTECT` y admin de solo lectura.
- [x] Colección de Apidog con intentos e historial, que comprueba resultado y motivo y no guarda tokens.
- [x] ER actualizado (DOT, draw.io, PNG y SVG) y README.
- [x] CREDENCIAL y los campos RFID de INTENTO_ACCESO implementados en el modelo, sin cambiar la API ni los datos de la demo.
- [x] Pruebas automáticas (`manage.py test`) en verde.
- [ ] Ejecutar en Apidog las carpetas 9 y 10 sobre `seed_demo` y guardar capturas reales.
- [ ] Demostrar la persistencia del historial reiniciando `runserver`.
- [ ] PR revisados por el compañero (sección 17).
- [ ] Hash final del commit revisado (sección 19).
- [ ] Cada integrante defiende su aporte y una decisión del flujo.

**Entrega 2** (integrada en `main`): cuatro CRUD, asignación a viviendas, JWT, permisos por alcance, ER, datos y colección.

## 16. Observaciones para la siguiente entrega

- **Medio QR:** el valor `qr` existe en `medio`, pero todavía no hay una ruta que lo registre.
- **Estado del dispositivo:** recibir la confirmación del dispositivo físico (`estado_dispositivo`, `contexto_proximidad`) para distinguir "autorizado" de "abrió de verdad".
- **CRUD de autorizaciones por API:** hoy se gestionan desde Django Admin y por API solo se consultan. Falta definir quién las administra: el staff, el administrador del terreno o el `PROPIETARIO_ADMIN`, para la puerta de su vivienda.
- Permitir que el propietario administrador cambie el rol o desactive una participación desde la API.
- Revisar el `CASCADE` de Persona sobre participaciones, trabajos y autorizaciones: con historial, puede convenir desactivar personas en vez de eliminarlas.
- Evaluar si un recurso fuera del alcance debe responder 404 en vez de 403, para no revelar qué `id` existen.
- Activar la lista negra de Simple JWT (`token_blacklist`) y la rotación del refresh, para poder cerrar sesión.
- Despliegue: `SECRET_KEY`, `DEBUG` y la clave de las cuentas de demo ya se leen del entorno (sección 20). Falta ejecutar la guía de AWS y publicar la URL base.

## 17. Ramas y PR

Trabajamos con una rama por tarea y commits pequeños en español. Cada rama entra a `main` mediante un PR que revisa el compañero antes de integrarlo.

- **Entrega 2:**
  - PR #1 (`feature/datos-pruebas-docs`): todo el segundo avance.
  - PR #2 (`fix/permisos-revision`): las correcciones de la revisión.
  - PR #3 y PR #4: el ER con `USUARIO` y el README.
- **Clase 4**, en ramas encadenadas (cada una sale de la anterior):
  1. `feature/intentos-acceso`: modelos TrabajadorTerreno, AutorizacionAcceso e IntentoAcceso, `decidir_acceso()` y `POST /api/intentos-acceso/`.
  2. `feature/historial`: consulta del historial con alcance, filtros, orden y paginación.
  3. `feature/semillas`: escenarios en `cargar_demo` y el comando `seed_demo`.
  4. `docs/clase4`: colección de Apidog, ER y README.
  5. `feature/credenciales` (sale de `docs/clase4`): modelo `Credencial` y campos RFID de `IntentoAcceso`, credenciales en las semillas, ER y README.
- `feature/consultas-lectura` (sale de `main`): consultas de solo lectura de trabajadores, autorizaciones y credenciales.
- `feature/filtros-listados` (sale de `main`): filtros en los listados de personas, terrenos, participaciones y puntos de acceso.
- `feature/paginacion-opcional` (sale de `main`): `page` opcional en todos los listados, sin cambiar su formato.
- `feature/despliegue-aws` (sale de `main`): configuración por variables de entorno, archivos de `despliegue/` y guía de AWS.
- **Evaluación 4**, en ramas encadenadas (cada una sale de la anterior y su PR se abre con base `main`):
  1. `feature/paginacion-ordenamiento`: paginación obligatoria y `?ordering=` en todos los listados.
  2. `feature/medios-acceso`: medios `uid`, `movil` y `qr`, credenciales `BLOQUEADA`, `POST /api/accesos/movil/` y `motivo_descripcion`.
  3. `feature/acceso-uid`: modelo `Dispositivo`, autenticación del lector y `POST /api/accesos/uid/`.
  4. `feature/operador`: modelo `OperadorTerreno`, alcance de solo consulta y cuenta `olga`.

No se suben `.venv`, `.env`, `db.sqlite3`, `staticfiles/`, `docs/`, contraseñas reales ni `__pycache__`.

## 18. Si algo falla

| Mensaje o síntoma | Cómo resolverlo |
| --- | --- |
| 404 al consultar una ruta inexistente | La API responde JSON con `detail: "El recurso solicitado no existe."`; revisar la URL |
| `ImproperlyConfigured: Falta SECRET_KEY` | Falta el `.env` local: `cp .env.example .env` (trae `DEBUG=True`) |
| `py` no se reconoce | Revisar la instalación de Python o usar `python` |
| No encuentra `manage.py` | Abrir la terminal dentro de `smartconnect` |
| `No module named django` o `rest_framework_simplejwt` | Ejecutar `pip install -r requirements.txt` con `.\.venv\Scripts\python.exe` |
| `no such table` o `no such column` | Ejecutar `manage.py migrate` |
| 401 en todas las peticiones | Falta el header `Authorization: Bearer <access>`, o el access venció: renovarlo o hacer login otra vez |
| 401 en el login | Usuario o clave incorrectos. `cargar_demo` o `seed_demo` restablecen `Demo1234!` (o el valor de `SEED_CLAVE_DEMO`) |
| 403 con token válido | La acción está fuera del alcance de esa cuenta, o la cuenta no tiene persona (en intentos); el `detail` explica el motivo |
| Un intento responde 201 con DENEGADO | Es correcto: el intento se registró. `motivo` y `motivo_descripcion` explican por qué no se permitió |
| `POST /api/accesos/movil/` responde 400 "Campos no permitidos" | El body solo puede traer `acceso` |
| `POST /api/accesos/uid/` responde 401 | Falta `X-Dispositivo-Clave`, la clave no es la del lector o el lector está inactivo. Esta ruta no acepta JWT. Si se perdió la clave, generar otra en el admin |
| El historial responde 400 | Un filtro tiene un valor inválido; la respuesta indica el campo |
| Un listado responde 404 con `?page=` | Esa página no existe: revisar `count` en la página 1 |
| Un listado responde 400 con `ordering` | Ese campo no se puede ordenar: la respuesta indica los campos válidos |
| Un listado viene vacío | La cuenta no tiene persona, no administra ni participa en nada, o el filtro no coincide |
| DELETE devuelve 409 | Hay datos relacionados o historial; el `detail` indica qué resolver o sugiere desactivar |
| Puerto 8000 ocupado | Ejecutar `manage.py runserver 8001` y cambiar `base_url` en Apidog |
| Los datos quedaron desordenados | `manage.py flush --noinput` y luego `manage.py seed_demo` (sección 3) |

- [Instalación de Django 5.2](https://docs.djangoproject.com/en/5.2/intro/install/)
- [Permisos en DRF](https://www.django-rest-framework.org/api-guide/permissions/)
- [Paginación en DRF](https://www.django-rest-framework.org/api-guide/pagination/)
- [Simple JWT](https://django-rest-framework-simplejwt.readthedocs.io/)
- [Importación de colecciones Postman en Apidog](https://docs.apidog.com/import-from-postman-635043m0)

## 19. Entrega

- Repositorio: <https://github.com/amaruprog14/smartconnect>
- Hash del commit revisado: pendiente; se agrega después de integrar los PR (`git rev-parse HEAD`).
- URL base en AWS: pendiente; se completa después del despliegue (sección 20).

## 20. Configuración y despliegue

La configuración que cambia entre la máquina local y el servidor se lee de **variables de entorno**. `config/settings.py` carga primero el archivo `.env` de la carpeta de `manage.py`, si existe; una variable ya definida en el sistema tiene prioridad sobre el `.env`.

**En local hay que crear el `.env` copiando `.env.example`**, que trae `DEBUG=True` y valores ficticios:

```bash
cp .env.example .env              # Git Bash, macOS y Linux
Copy-Item .env.example .env       # PowerShell
```

Sin `.env`, `DEBUG` vale `False` y Django exige `SECRET_KEY`: se detiene con `ImproperlyConfigured: Falta SECRET_KEY`. El `.env` está en `.gitignore` y nunca se sube.

| Variable | Por defecto | Uso |
| --- | --- | --- |
| `DEBUG` | `False` | `True` solo en local |
| `SECRET_KEY` | Clave de desarrollo, solo con `DEBUG=True` | Firma sesiones y JWT. Obligatoria con `DEBUG=False` |
| `ALLOWED_HOSTS` | `127.0.0.1,localhost` | Nombres que atiende Django, separados por comas |
| `CSRF_TRUSTED_ORIGINS` | (vacía) | Orígenes con esquema (`https://...`), necesarios para `/admin/` por HTTPS |
| `DATABASE_URL` | (vacía: SQLite en `db.sqlite3`) | Opcional, por ejemplo `postgres://usuario:clave@host:5432/base` (requiere `psycopg[binary]`) |
| `SECURE_SSL_REDIRECT` | `True` | Con `DEBUG=False`: redirige HTTP a HTTPS |
| `SECURE_HSTS_SECONDS`, `SECURE_HSTS_INCLUDE_SUBDOMAINS`, `SECURE_HSTS_PRELOAD` | `0`, `True`, `False` | Con `DEBUG=False`: HSTS, se activa cuando el HTTPS funciona |
| `SEED_CLAVE_DEMO` | `Demo1234!` con `DEBUG=True`; sin valor con `DEBUG=False` | Contraseña de las cuentas de `cargar_demo` y `seed_demo` (staff, ana, diego, sofia, tomas y olga). En el servidor es obligatoria |
| `DISPOSITIVO_CLAVE_DEMO` | (vacía) | Base de las claves de los lectores de la demo: cada uno usa este valor más `-principal` o `-peatonal` (sección 10). Vacía: `cargar_demo` genera una clave al crear cada lector y la muestra una vez |
| `CANJE_QR_THROTTLE` | `10/min` | Reservada: tasa del alcance `canje_qr` de DRF para el futuro canje de QR |
| `DJANGO_LOG_LEVEL` | `ERROR` | Nivel de los mensajes de Django en consola |

Con `DEBUG=False` también se activan `SECURE_PROXY_SSL_HEADER` (nginx avisa el HTTPS con `X-Forwarded-Proto`), `SESSION_COOKIE_SECURE` y `CSRF_COOKIE_SECURE`. Los estáticos del admin los sirve whitenoise desde `STATIC_ROOT` (`staticfiles/`, tras `collectstatic`).

Para revisar la configuración activa sin mostrar secretos:

```bash
python manage.py verificar_despliegue    # DEBUG, ALLOWED_HOSTS, base de datos, origen de SECRET_KEY y avisos
python manage.py check --deploy          # revisión de seguridad de Django (con el .env del servidor)
```

**Despliegue en AWS:** la guía paso a paso para una EC2 Ubuntu 24.04 (`t2.micro` o `t3.micro`) con gunicorn, nginx, dominio gratuito de sslip.io y HTTPS con certbot está en [`despliegue/GUIA_AWS.md`](despliegue/GUIA_AWS.md). La carpeta también trae el servicio systemd ([`gunicorn.service`](despliegue/gunicorn.service)) y el sitio nginx ([`nginx-smartconnect.conf`](despliegue/nginx-smartconnect.conf)).

**URL base en AWS:** pendiente; se completa después del despliegue (por ejemplo `https://3-90-1-2.sslip.io`).
