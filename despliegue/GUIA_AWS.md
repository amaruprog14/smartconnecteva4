# Guía de despliegue en AWS (EC2 · Ubuntu 24.04)

## Servidor real: Amazon Linux 2023

La guía está escrita para Ubuntu 24.04, pero el servidor desplegado de SmartConnect es una EC2 `t3.micro` con **Amazon Linux 2023**, IP elástica `54.209.115.24` y dominio `54-209-115-24.sslip.io` (<https://54-209-115-24.sslip.io/api/info/>). Los pasos son los mismos salvo estas diferencias:

| Paso | Ubuntu 24.04 (esta guía) | Amazon Linux 2023 (servidor real) |
| --- | --- | --- |
| Paquetes | `apt` | `dnf`: `sudo dnf install -y git python3.11 nginx cronie` |
| Entorno virtual | `python3 -m venv .venv` | `python3.11 -m venv .venv` |
| Usuario SSH | `ubuntu` | `ec2-user` |
| `gunicorn.service` | `User=ubuntu`, `Group=ubuntu`, rutas `/home/ubuntu/...` | `User=ec2-user`, `Group=ec2-user`, rutas `/home/ec2-user/smartconnect` en `WorkingDirectory` y `ExecStart` |
| Sitio nginx | `/etc/nginx/sites-available/` y enlace en `sites-enabled/` | Un solo archivo: `/etc/nginx/conf.d/smartconnect.conf` (no existen `sites-available` ni `sites-enabled`) |
| certbot | Paquete `certbot` y temporizador de systemd | certbot instalado en un entorno virtual en `/opt/certbot`; renovación con un archivo en `/etc/cron.d/certbot` y `crond` habilitado |
| IP y dominio | `3.90.1.2` y `3-90-1-2.sslip.io` (ejemplo) | `54.209.115.24` y `54-209-115-24.sslip.io` |

Comandos equivalentes para esas diferencias:

```bash
# Paquetes y entorno virtual
sudo dnf install -y git python3.11 nginx cronie
python3.11 -m venv .venv

# Servicio systemd con ec2-user
sudo cp ~/smartconnect/despliegue/gunicorn.service /etc/systemd/system/gunicorn.service
sudo sed -i "s/ubuntu/ec2-user/g" /etc/systemd/system/gunicorn.service

# Sitio nginx
sudo cp ~/smartconnect/despliegue/nginx-smartconnect.conf /etc/nginx/conf.d/smartconnect.conf
sudo sed -i "s/3-90-1-2.sslip.io/54-209-115-24.sslip.io/g" /etc/nginx/conf.d/smartconnect.conf
sudo nginx -t && sudo systemctl enable --now nginx

# certbot en un entorno virtual
sudo python3.11 -m venv /opt/certbot
sudo /opt/certbot/bin/pip install --upgrade pip
sudo /opt/certbot/bin/pip install certbot certbot-nginx
sudo ln -s /opt/certbot/bin/certbot /usr/bin/certbot
sudo certbot --nginx -d 54-209-115-24.sslip.io

# Renovación automática con cron
echo "0 0,12 * * * root /opt/certbot/bin/python -c 'import random, time; time.sleep(random.random() * 3600)' && certbot renew -q" | sudo tee /etc/cron.d/certbot
sudo systemctl enable --now crond
```

- Python 3.11 es compatible con Django 5.2.
- El `.env` del servidor se crea igual que en el paso d) y queda con `chmod 600`, con `DEBUG=False`. La base de datos es SQLite.


Despliegue de SmartConnect en una instancia EC2 `t2.micro` o `t3.micro` con:

```
Internet ──HTTPS 443──► nginx ──HTTP 127.0.0.1:8000──► gunicorn ──► Django (SQLite)
                        (certificado Let's Encrypt)      (systemd)     (whitenoise sirve /static/)
```

- **nginx** recibe el tráfico, termina el HTTPS y reenvía a gunicorn con la cabecera `X-Forwarded-Proto`.
- **gunicorn** ejecuta Django como servicio de systemd y solo escucha en `127.0.0.1`.
- **whitenoise** sirve los estáticos del admin desde `staticfiles/`, así que nginx no necesita leer archivos del proyecto.
- Los secretos viven en un `.env` creado en el servidor. **Nunca se sube al repositorio.**

En toda la guía se usa como ejemplo la IP elástica `3.90.1.2` y el dominio `3-90-1-2.sslip.io`. Reemplázalos por los tuyos.

| Archivo | Uso |
| --- | --- |
| [`gunicorn.service`](gunicorn.service) | Servicio systemd de gunicorn |
| [`nginx-smartconnect.conf`](nginx-smartconnect.conf) | Sitio nginx (proxy a gunicorn) |
| [`../.env.example`](../.env.example) | Todas las variables de entorno, con comentarios |

---

## a) Crear la instancia, el par de claves y el Security Group

En la consola de AWS, **EC2 → Instancias → Lanzar instancias**:

1. **Nombre:** `smartconnect`.
2. **Imagen (AMI):** *Ubuntu Server 24.04 LTS (HVM), SSD Volume Type*, arquitectura **64 bits (x86)**.
3. **Tipo de instancia:** `t2.micro` o `t3.micro` (la que la consola marque como apta para la capa gratuita en tu región).
4. **Par de claves → Crear un nuevo par de claves:**
   - Nombre `smartconnect`, tipo **ED25519**, formato **.pem**.
   - Se descarga `smartconnect.pem` **una sola vez**. Guárdalo fuera del repositorio (por ejemplo en `C:\Users\<tu-usuario>\.ssh\`).
5. **Configuración de red → Editar → Crear grupo de seguridad** `smartconnect-sg` con estas reglas de entrada:

   | Tipo | Puerto | Origen | Para qué |
   | --- | --- | --- | --- |
   | SSH | 22 | **Mi IP** | Administrar el servidor. Solo desde tu IP |
   | HTTP | 80 | `0.0.0.0/0` y `::/0` | Validación de certbot y redirección a HTTPS |
   | HTTPS | 443 | `0.0.0.0/0` y `::/0` | La API |

   No abras el 8000: gunicorn solo escucha en `127.0.0.1`.
6. **Almacenamiento:** 8 GiB `gp3` es suficiente (puedes subir a 20 GiB dentro de la capa gratuita).
7. **Lanzar instancia.**

> Si tu IP de casa cambia, SSH dejará de responder (timeout). Edita la regla 22 del Security Group y vuelve a elegir **Mi IP**.

## b) IP elástica

Sin IP elástica, la IP pública cambia cada vez que la instancia se detiene, y con ella el dominio y el certificado.

1. **EC2 → Red y seguridad → Direcciones IP elásticas → Asignar dirección IP elástica → Asignar.**
2. Selecciónala → **Acciones → Asociar dirección IP elástica** → instancia `smartconnect` → **Asociar**.
3. Anota la IP (en el ejemplo, `3.90.1.2`).

> AWS cobra por hora cada IPv4 pública fuera de la capa gratuita, también las elásticas sin asociar. Si terminas la instancia, **libera** la IP elástica.

Conéctate por SSH desde tu equipo:

```powershell
# PowerShell (Windows). Solo la primera vez: deja el .pem legible solo para tu usuario.
icacls $HOME\.ssh\smartconnect.pem /inheritance:r
icacls $HOME\.ssh\smartconnect.pem /grant:r "$($env:USERNAME):(R)"

ssh -i $HOME\.ssh\smartconnect.pem ubuntu@3.90.1.2
```

```bash
# Git Bash, macOS o Linux
chmod 400 ~/.ssh/smartconnect.pem
ssh -i ~/.ssh/smartconnect.pem ubuntu@3.90.1.2
```

Todo lo que sigue se ejecuta **en el servidor**, como el usuario `ubuntu`.

## c) Instalar paquetes, clonar el repositorio y crear el entorno

```bash
sudo apt update && sudo apt upgrade -y
sudo apt install -y python3-venv python3-pip nginx git

cd ~
git clone https://github.com/amaruprog14/smartconnecteva4.git smartconnect
cd ~/smartconnect

python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

- Ubuntu 24.04 trae Python 3.12, que es la versión mínima del proyecto.
- Si `apt upgrade` pide reiniciar servicios, acepta los valores por defecto. Si avisa de un kernel nuevo, `sudo reboot` y vuelve a conectarte.
- Para desplegar una rama distinta de `main`: `git checkout <rama>` antes de `pip install`.

Define el dominio en una variable de la sesión (se usa en los pasos siguientes; repítelo si abres otra sesión SSH):

```bash
DOMINIO=3-90-1-2.sslip.io
```

## d) Crear el `.env` del servidor

El `.env` solo existe en el servidor: está en `.gitignore` y no se sube nunca. Este bloque genera `SECRET_KEY` y la clave de las cuentas de demo con valores aleatorios:

```bash
cd ~/smartconnect
cat > .env <<EOF
DEBUG=False
SECRET_KEY=$(python3 -c 'import secrets; print(secrets.token_urlsafe(50))')
ALLOWED_HOSTS=$DOMINIO
CSRF_TRUSTED_ORIGINS=https://$DOMINIO
DATABASE_URL=
# False hasta que certbot instale el certificado (paso g).
SECURE_SSL_REDIRECT=False
SECURE_HSTS_SECONDS=0
SECURE_HSTS_INCLUDE_SUBDOMAINS=True
SECURE_HSTS_PRELOAD=False
SEED_CLAVE_DEMO=$(python3 -c 'import secrets; print(secrets.token_urlsafe(12))')
DISPOSITIVO_CLAVE_DEMO=$(python3 -c 'import secrets; print(secrets.token_urlsafe(24))')
CANJE_QR_THROTTLE=10/min
DJANGO_LOG_LEVEL=ERROR
EOF
chmod 600 .env
```

- `chmod 600`: solo `ubuntu` puede leerlo.
- La contraseña de las cuentas de demo (`staff`, `ana`, `diego`, `sofia`, `tomas`) es la del `.env`, **no** `Demo1234!` del README. Para verla: `grep SEED_CLAVE_DEMO .env`.
- Cada variable está explicada en [`.env.example`](../.env.example). Para editar a mano: `nano .env` y luego `sudo systemctl restart gunicorn`.
- **Opcional, PostgreSQL:** con `DATABASE_URL=postgres://usuario:clave@host:5432/base` (por ejemplo, una base de Amazon RDS) se usa esa base en lugar de SQLite. Requiere `python -m pip install "psycopg[binary]"`. En una t2.micro, SQLite es suficiente para esta entrega.

## e) Migraciones, estáticos y datos de demo

```bash
cd ~/smartconnect
source .venv/bin/activate
python manage.py migrate
python manage.py collectstatic --noinput
python manage.py seed_demo
python manage.py verificar_despliegue
python manage.py check --deploy
```

- `collectstatic` copia los estáticos del admin a `staticfiles/`. Con `DEBUG=False` es obligatorio: sin él, `/admin/` responde 500.
- `seed_demo` se niega a correr si falta `SEED_CLAVE_DEMO` (con `DEBUG=False` no hay clave por defecto).
- `verificar_despliegue` muestra DEBUG, ALLOWED_HOSTS, la base de datos y si SECRET_KEY viene del entorno, **sin imprimir secretos**. En este punto avisa que `SECURE_SSL_REDIRECT=False` (se corrige en el paso g).
- `check --deploy`: en este punto es normal ver `security.W008` (redirección a HTTPS) y `security.W004` (HSTS). Ver [qué avisos de `check --deploy` no aplican](#avisos-de-check---deploy).

## f) gunicorn con systemd y nginx

**1. Probar gunicorn a mano** (Ctrl+C para detenerlo):

```bash
cd ~/smartconnect
.venv/bin/gunicorn config.wsgi:application --bind 127.0.0.1:8000
# En otra sesión SSH:
DOMINIO=3-90-1-2.sslip.io
curl -s -H "Host: $DOMINIO" http://127.0.0.1:8000/api/info/
```

**2. Servicio systemd.** El archivo supone el usuario `ubuntu` y el repositorio en `/home/ubuntu/smartconnect`:

```bash
sudo cp ~/smartconnect/despliegue/gunicorn.service /etc/systemd/system/gunicorn.service
sudo systemctl daemon-reload
sudo systemctl enable --now gunicorn
sudo systemctl status gunicorn --no-pager
```

Debe decir `active (running)`. Los registros: `journalctl -u gunicorn -n 50 --no-pager`.

**3. Sitio nginx:**

```bash
sudo cp ~/smartconnect/despliegue/nginx-smartconnect.conf /etc/nginx/sites-available/smartconnect
sudo sed -i "s/3-90-1-2.sslip.io/$DOMINIO/g" /etc/nginx/sites-available/smartconnect
sudo ln -s /etc/nginx/sites-available/smartconnect /etc/nginx/sites-enabled/smartconnect
sudo rm -f /etc/nginx/sites-enabled/default
sudo nginx -t
sudo systemctl reload nginx
```

- Se quita el sitio `default` porque el archivo trae su propio `default_server`, que cierra sin respuesta las peticiones a la IP o a otros nombres.
- Prueba desde tu equipo: `curl http://3-90-1-2.sslip.io/api/info/` debe devolver el JSON del proyecto.

## g) Dominio gratuito con sslip.io y HTTPS con certbot

**sslip.io** es un DNS público que responde con la IP escrita en el propio nombre: `3-90-1-2.sslip.io` → `3.90.1.2`. No hay que registrarse ni configurar nada; basta con escribir la IP elástica con guiones. Compruébalo:

```bash
getent hosts 3-90-1-2.sslip.io     # debe mostrar 3.90.1.2
```

Let's Encrypt emite certificados para ese nombre como para cualquier dominio. Con el puerto 80 abierto y nginx ya respondiendo (paso f):

```bash
sudo apt install -y certbot python3-certbot-nginx
sudo certbot --nginx -d $DOMINIO
```

- certbot pide un correo (avisos de vencimiento) y aceptar los términos. Si pregunta por la redirección, elige **redirigir** HTTP a HTTPS.
- Agrega al sitio `smartconnect` el bloque `listen 443 ssl` con el certificado y la redirección de 80 a 443.

**Renovación automática.** Los certificados duran 90 días. El paquete de certbot instala un temporizador de systemd que los renueva solo:

```bash
systemctl list-timers | grep certbot     # certbot.timer, dos veces al día
sudo certbot renew --dry-run             # simula la renovación: debe terminar sin errores
```

**Activar la seguridad HTTPS en Django.** Con el certificado funcionando:

```bash
cd ~/smartconnect
sed -i 's/^SECURE_SSL_REDIRECT=.*/SECURE_SSL_REDIRECT=True/' .env
sed -i 's/^SECURE_HSTS_SECONDS=.*/SECURE_HSTS_SECONDS=3600/' .env
sudo systemctl restart gunicorn
.venv/bin/python manage.py verificar_despliegue
.venv/bin/python manage.py check --deploy
```

- HSTS hace que el navegador recuerde usar solo HTTPS durante ese tiempo. Empieza con 3600 (1 hora); cuando todo funcione unos días, puedes subirlo a `31536000` (1 año).
- `check --deploy` debe mostrar solo `security.W021` (ver más abajo).

### Avisos de `check --deploy`

Con el `.env` final de este paso, `check --deploy` deja un único aviso. Los demás aparecen solo en etapas intermedias:

| Aviso | Cuándo aparece | Qué hacer |
| --- | --- | --- |
| `security.W021` (HSTS preload) | Con HSTS activo (`SECURE_HSTS_SECONDS` mayor que 0) | **No aplica.** La lista *preload* de los navegadores solo admite dominios registrados propios; un subdominio de sslip.io no se puede inscribir. Se deja `SECURE_HSTS_PRELOAD=False` |
| `security.W008` (SSL redirect) | Antes del paso g | Temporal: `SECURE_SSL_REDIRECT=False` hasta tener certificado. Después, `True` |
| `security.W004` (HSTS) | Antes del paso g | Temporal: `SECURE_HSTS_SECONDS=0` hasta tener certificado. Después, `3600` o más |
| `security.W018` (DEBUG) | Si `DEBUG=True` | Nunca en el servidor: `DEBUG=False` |
| `security.W009` (SECRET_KEY) | Si la clave es corta o de ejemplo | Generarla con `secrets.token_urlsafe(50)` como en el paso d |

## h) Verificación

Desde tu equipo (en PowerShell usa `curl.exe` en vez de `curl`):

```bash
DOMINIO=3-90-1-2.sslip.io

# 1. Info pública: 200 con el JSON del proyecto.
curl -i https://$DOMINIO/api/info/

# 2. HTTP redirige a HTTPS: 301 con Location: https://...
curl -I http://$DOMINIO/api/info/

# 3. Login JWT: 200 con "access" y "refresh". La clave es SEED_CLAVE_DEMO del .env del servidor.
curl -i -X POST https://$DOMINIO/api/token/ \
  -H "Content-Type: application/json" \
  -d '{"username": "staff", "password": "<SEED_CLAVE_DEMO>"}'

# 4. Ruta protegida sin token: 401.
curl -i https://$DOMINIO/api/personas/

# 5. La misma ruta con el access del paso 3: 200.
curl -i https://$DOMINIO/api/personas/ -H "Authorization: Bearer <access>"

# 6. Ruta inexistente: 404 con Content-Type: application/json y {"detail": "El recurso solicitado no existe."}
curl -i https://$DOMINIO/api/no-existe/

# 7. Admin con estilos: 200 y el CSS servido por whitenoise.
curl -I https://$DOMINIO/static/admin/css/base.css
```

En el navegador, `https://3-90-1-2.sslip.io/admin/` debe mostrar el candado y el login del admin con estilos (cuenta `staff`).

Con el dominio funcionando, completa la **URL base de AWS** en el README y en Apidog (`https://3-90-1-2.sslip.io`).

## i) Cómo actualizar

Cada vez que haya cambios en la rama desplegada:

```bash
cd ~/smartconnect
git pull
source .venv/bin/activate
python -m pip install -r requirements.txt
python manage.py migrate
python manage.py collectstatic --noinput
sudo systemctl restart gunicorn
python manage.py verificar_despliegue
curl -s https://$DOMINIO/api/info/
```

- `git pull` no toca el `.env` ni `db.sqlite3` (ambos están en `.gitignore`).
- Si el `.env.example` trae variables nuevas, agrégalas también al `.env` del servidor.
- Después de editar el `.env`, siempre `sudo systemctl restart gunicorn`: los cambios se leen al arrancar.
- Respaldo rápido de la base antes de una migración grande: `cp db.sqlite3 ~/db-$(date +%F).sqlite3`.

## j) Problemas frecuentes

**502 Bad Gateway** — nginx no logra hablar con gunicorn.

```bash
sudo systemctl status gunicorn --no-pager
journalctl -u gunicorn -n 50 --no-pager
```

- `ImproperlyConfigured: Falta SECRET_KEY`: no existe `.env` o le falta `SECRET_KEY` (paso d).
- `No such file or directory` en `ExecStart`: la ruta del servicio no coincide con el repositorio o falta `.venv`. Revisa `/etc/systemd/system/gunicorn.service`, luego `sudo systemctl daemon-reload && sudo systemctl restart gunicorn`.
- `ModuleNotFoundError`: faltó `pip install -r requirements.txt` dentro de `.venv`.

**400 Bad Request / `DisallowedHost`** — el nombre usado no está en `ALLOWED_HOSTS`.

- `ALLOWED_HOSTS` debe tener el dominio exacto, sin `https://` ni `/` final: `ALLOWED_HOSTS=3-90-1-2.sslip.io`.
- Si la IP elástica cambió, cambia también el dominio en el `.env`, en nginx y vuelve a ejecutar certbot.
- Reinicia gunicorn después de editar el `.env`.

**`CSRF verification failed` al entrar a /admin/** — falta el origen en `CSRF_TRUSTED_ORIGINS`, con esquema: `CSRF_TRUSTED_ORIGINS=https://3-90-1-2.sslip.io`. Con `SESSION_COOKIE_SECURE` y `CSRF_COOKIE_SECURE`, el login del admin solo funciona por HTTPS.

**Admin sin estilos, o 500 con `Missing staticfiles manifest entry`** — falta `collectstatic`:

```bash
.venv/bin/python manage.py collectstatic --noinput
sudo systemctl restart gunicorn
```

whitenoise sirve `/static/`; nginx no necesita una `location /static/`.

**SQLite: `attempt to write a readonly database` o `unable to open database file`** — gunicorn corre como `ubuntu` y necesita escribir **el archivo y su carpeta** (SQLite crea archivos temporales junto a la base). Suele pasar si `migrate` se ejecutó con `sudo`:

```bash
sudo chown ubuntu:ubuntu ~/smartconnect ~/smartconnect/db.sqlite3
chmod 664 ~/smartconnect/db.sqlite3
sudo systemctl restart gunicorn
```

No ejecutes `manage.py` con `sudo`.

**Demasiadas redirecciones (`ERR_TOO_MANY_REDIRECTS`)** — Django no ve que la petición llegó por HTTPS. Revisa que el sitio nginx tenga `proxy_set_header X-Forwarded-Proto $scheme;` y recarga nginx.

**certbot falla** — revisa que el puerto 80 esté abierto en el Security Group, que `getent hosts $DOMINIO` devuelva la IP elástica y que `curl http://$DOMINIO/api/info/` responda antes de pedir el certificado. Si aparece un límite de emisión (*rate limit*) de Let's Encrypt, espera a que se libere y vuelve a intentarlo.

**SSH no responde (timeout)** — tu IP cambió: actualiza la regla 22 del Security Group con **Mi IP**.

**`pip install` se queda sin memoria en la t2.micro** — agrega 1 GB de swap:

```bash
sudo fallocate -l 1G /swapfile && sudo chmod 600 /swapfile
sudo mkswap /swapfile && sudo swapon /swapfile
echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab
```
