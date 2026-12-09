import hashlib
import hmac
import secrets
from django.conf import settings
from django.core.exceptions import ValidationError
from datetime import timedelta
from django.core.validators import MaxValueValidator, MinLengthValidator, MinValueValidator, RegexValidator
from django.db import models
from django.utils import timezone

class PuntoAcceso(models.Model):
    class Tipo(models.TextChoices):
        PUERTA = 'PUERTA', 'Puerta'
        PORTON = 'PORTON', 'Portón'

    terreno = models.ForeignKey('terrenos.Terreno', on_delete=models.PROTECT, related_name='puntos_acceso')
    # Vacía para accesos comunes del terreno; con valor para el acceso privado de una vivienda.
    vivienda = models.ForeignKey(
        'viviendas.Vivienda', on_delete=models.PROTECT, null=True, blank=True, related_name='puntos_acceso',
    )
    nombre = models.CharField(max_length=100, validators=[MinLengthValidator(3)])
    tipo = models.CharField(max_length=20, choices=Tipo.choices)
    activo = models.BooleanField(default=True)

    class Meta:
        ordering = ['id']
        verbose_name = 'punto de acceso'
        verbose_name_plural = 'puntos de acceso'

    def clean(self):
        # Misma regla que el serializer, para que el admin tampoco la salte.
        if self.vivienda_id and self.terreno_id and self.vivienda.terreno_id != self.terreno_id:
            raise ValidationError({'vivienda': 'La vivienda debe pertenecer al mismo terreno del punto de acceso.'})

    def __str__(self):
        return f'{self.nombre} ({self.terreno})'


class AutorizacionAcceso(models.Model):
    """Permiso de una persona para usar un punto de acceso, opcionalmente acotado por fechas."""

    # CASCADE: la autorización pierde sentido sin la persona o sin el punto.
    persona = models.ForeignKey('personas.Persona', on_delete=models.CASCADE, related_name='autorizaciones')
    punto_acceso = models.ForeignKey(PuntoAcceso, on_delete=models.CASCADE, related_name='autorizaciones')
    activa = models.BooleanField(default=True)
    # Vacías: sin límite por ese lado.
    valida_desde = models.DateTimeField(null=True, blank=True)
    valida_hasta = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['id']
        verbose_name = 'autorización de acceso'
        verbose_name_plural = 'autorizaciones de acceso'
        constraints = [
            models.UniqueConstraint(fields=['persona', 'punto_acceso'], name='autorizacion_unica_persona_punto'),
        ]

    def clean(self):
        if self.valida_desde and self.valida_hasta and self.valida_desde > self.valida_hasta:
            raise ValidationError({'valida_hasta': 'valida_hasta debe ser igual o posterior a valida_desde.'})

    def en_rango(self, ahora):
        """True si `ahora` está dentro de las fechas (una fecha vacía no limita)."""
        return (self.valida_desde is None or self.valida_desde <= ahora) and (
            self.valida_hasta is None or self.valida_hasta >= ahora
        )

    def vigente_en(self, ahora):
        return self.activa and self.en_rango(ahora)

    def __str__(self):
        return f'{self.persona} en {self.punto_acceso}'


class Credencial(models.Model):
    """Tarjeta o llavero de una persona. Se identifica por el uid que lee el lector.

    Solo una credencial ACTIVA puede abrir. BLOQUEADA es temporal (por ejemplo, una
    tarjeta extraviada que puede aparecer) y REVOCADA es definitiva.
    """

    class Estado(models.TextChoices):
        ACTIVA = 'ACTIVA', 'Activa'
        BLOQUEADA = 'BLOQUEADA', 'Bloqueada'
        REVOCADA = 'REVOCADA', 'Revocada'

    uid = models.CharField(max_length=64, unique=True)
    # PROTECT: una credencial registrada no desaparece al borrar a su persona (puede tener historial).
    persona = models.ForeignKey('personas.Persona', on_delete=models.PROTECT, related_name='credenciales')
    estado = models.CharField(max_length=20, choices=Estado.choices, default=Estado.ACTIVA)

    class Meta:
        ordering = ['id']
        verbose_name = 'credencial'
        verbose_name_plural = 'credenciales'

    def __str__(self):
        return f'{self.uid} ({self.get_estado_display()}) - {self.persona}'


class IntentoAcceso(models.Model):
    """Historial de intentos de apertura. Solo crece: no se edita ni se elimina."""

    class Medio(models.TextChoices):
        UID = 'uid', 'UID (tarjeta o llavero)'
        MOVIL = 'movil', 'Móvil'
        QR = 'qr', 'Código QR'

    class Resultado(models.TextChoices):
        PERMITIDO = 'PERMITIDO', 'Permitido'
        DENEGADO = 'DENEGADO', 'Denegado'

    class Motivo(models.TextChoices):
        # La etiqueta es el texto legible que la API entrega como motivo_descripcion.
        AUTORIZADO = 'AUTORIZADO', 'Autorización vigente'
        SIN_AUTORIZACION = 'SIN_AUTORIZACION', 'Sin autorización para este acceso'
        AUTORIZACION_INACTIVA = 'AUTORIZACION_INACTIVA', 'Autorización inactiva'
        AUTORIZACION_FUERA_DE_VIGENCIA = 'AUTORIZACION_FUERA_DE_VIGENCIA', 'Autorización fuera de su vigencia'
        ACCESO_INACTIVO = 'ACCESO_INACTIVO', 'Acceso inactivo'
        CREDENCIAL_DESCONOCIDA = 'CREDENCIAL_DESCONOCIDA', 'Credencial desconocida'
        CREDENCIAL_INACTIVA = 'CREDENCIAL_INACTIVA', 'Credencial bloqueada o revocada'
        # Medio qr (invitaciones).
        INVITACION_VIGENTE = 'INVITACION_VIGENTE', 'Invitación vigente'
        CODIGO_DESCONOCIDO = 'CODIGO_DESCONOCIDO', 'Código de invitación desconocido'
        ACCESO_INCORRECTO = 'ACCESO_INCORRECTO', 'La invitación es para otro acceso'
        INVITACION_VENCIDA = 'INVITACION_VENCIDA', 'Invitación vencida'
        INVITACION_REVOCADA = 'INVITACION_REVOCADA', 'Invitación revocada'
        INVITACION_UTILIZADA = 'INVITACION_UTILIZADA', 'Invitación ya utilizada'

    # PROTECT en ambos lados: borrar la persona o el punto no puede borrar el historial.
    # null queda para un uid desconocido (CREDENCIAL_DESCONOCIDA).
    persona = models.ForeignKey(
        'personas.Persona', on_delete=models.PROTECT, null=True, blank=True, related_name='intentos',
    )
    punto_acceso = models.ForeignKey(PuntoAcceso, on_delete=models.PROTECT, related_name='intentos')
    medio = models.CharField(max_length=10, choices=Medio.choices, default=Medio.MOVIL)
    # Sin auto_now_add: la API usa la hora del servidor y las semillas pueden fijar fechas.
    fecha_hora = models.DateTimeField(default=timezone.now)
    resultado = models.CharField(max_length=10, choices=Resultado.choices)
    motivo = models.CharField(max_length=40, choices=Motivo.choices)
    # Datos del medio. Por móvil: contexto_proximidad="simulada" y el resto en null.
    # Por uid (lector): credencial, uid_recibido y estado_dispositivo.
    credencial = models.ForeignKey(
        Credencial, on_delete=models.PROTECT, null=True, blank=True, related_name='intentos',
    )
    uid_recibido = models.CharField(max_length=64, null=True, blank=True)
    estado_dispositivo = models.CharField(max_length=40, null=True, blank=True)
    contexto_proximidad = models.CharField(max_length=100, null=True, blank=True)
    # Por qr: la invitación (null si el código es desconocido), el nombre del invitado y quién lo invitó.
    # El código del QR nunca se guarda en el historial.
    invitacion = models.ForeignKey(
        'Invitacion', on_delete=models.PROTECT, null=True, blank=True, related_name='intentos',
    )
    invitado_nombre = models.CharField(max_length=100, null=True, blank=True)
    solicitante = models.ForeignKey(
        'personas.Persona', on_delete=models.PROTECT, null=True, blank=True, related_name='intentos_de_invitados',
    )

    class Meta:
        ordering = ['-fecha_hora', '-id']
        verbose_name = 'intento de acceso'
        verbose_name_plural = 'intentos de acceso'
        indexes = [
            models.Index(fields=['punto_acceso', 'fecha_hora'], name='intento_punto_fecha_idx'),
            models.Index(fields=['persona', 'fecha_hora'], name='intento_persona_fecha_idx'),
        ]

    def __str__(self):
        return f'{self.get_resultado_display()} ({self.motivo}) - {self.persona} en {self.punto_acceso}'


class Dispositivo(models.Model):
    """Lector instalado en un punto de acceso. Se autentica con una clave propia, no con JWT.

    La clave nunca se guarda: clave_hash es un HMAC-SHA256 de la clave con la SECRET_KEY
    del proyecto. Es determinista, así que la API encuentra el dispositivo buscando el
    hash de la clave recibida (un índice único), sin revisar uno por uno; y sin la
    SECRET_KEY no sirve para probar claves por fuerza bruta. Las claves que genera el
    proyecto son aleatorias (secrets). Cambiar la SECRET_KEY invalida todas las claves.
    """

    nombre = models.CharField(max_length=100, validators=[MinLengthValidator(3)])
    # PROTECT: no se elimina un punto que tiene lectores instalados.
    punto_acceso = models.ForeignKey(PuntoAcceso, on_delete=models.PROTECT, related_name='dispositivos')
    clave_hash = models.CharField(max_length=64, unique=True, editable=False)
    # Opcional; si se indica, no se repite entre dispositivos.
    mac = models.CharField(
        max_length=17, unique=True, null=True, blank=True,
        validators=[RegexValidator(r'^([0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}$', 'Usa el formato AA:BB:CC:DD:EE:FF.')],
    )
    activo = models.BooleanField(default=True)
    creado_en = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['id']
        verbose_name = 'dispositivo'
        verbose_name_plural = 'dispositivos'

    @staticmethod
    def hash_de(clave):
        return hmac.new(settings.SECRET_KEY.encode(), clave.encode(), hashlib.sha256).hexdigest()

    def establecer_clave(self, clave):
        """Guarda solo el hash de la clave (hay que llamar a save() después)."""
        self.clave_hash = self.hash_de(clave)

    def generar_clave(self):
        """Asigna una clave aleatoria nueva y la devuelve: es la única vez que se conoce en texto plano."""
        clave = secrets.token_urlsafe(24)
        self.establecer_clave(clave)
        return clave

    def verificar_clave(self, clave):
        return hmac.compare_digest(self.clave_hash, self.hash_de(clave))

    @classmethod
    def por_clave(cls, clave):
        """Dispositivo cuya clave es `clave`, o None. Busca por el hash, nunca por la clave."""
        return cls.objects.select_related('punto_acceso').filter(clave_hash=cls.hash_de(clave)).first()

    def __str__(self):
        return f'{self.nombre} ({self.punto_acceso})'


def generar_codigo_invitacion():
    """Código aleatorio del QR: 32 bytes de secrets, en base64 url (43 caracteres)."""
    return secrets.token_urlsafe(32)


DURACION_VALIDADORES = [MinValueValidator(1), MaxValueValidator(1440)]


class Invitacion(models.Model):
    """Invitación de un solo uso para entrar por un punto de acceso con un código QR.

    vence_en = emitida_en + duracion_minutos. El estado guardado es VIGENTE, UTILIZADA o
    REVOCADA; VENCIDA no se guarda: es el estado efectivo de una VIGENTE cuyo vence_en ya pasó.
    El código es un secreto: no se edita por la API, no se imprime y no va al historial.
    """

    class Estado(models.TextChoices):
        VIGENTE = 'VIGENTE', 'Vigente'
        UTILIZADA = 'UTILIZADA', 'Utilizada'
        REVOCADA = 'REVOCADA', 'Revocada'

    VENCIDA = 'VENCIDA'  # Solo estado efectivo, nunca guardado.

    solicitante = models.ForeignKey('personas.Persona', on_delete=models.PROTECT, related_name='invitaciones')
    nombre_invitado = models.CharField(max_length=100, validators=[MinLengthValidator(3)])
    punto_acceso = models.ForeignKey(PuntoAcceso, on_delete=models.PROTECT, related_name='invitaciones')
    codigo = models.CharField(max_length=64, unique=True, editable=False, default=generar_codigo_invitacion)
    emitida_en = models.DateTimeField(default=timezone.now)
    duracion_minutos = models.PositiveSmallIntegerField(validators=DURACION_VALIDADORES)
    vence_en = models.DateTimeField()
    estado = models.CharField(max_length=10, choices=Estado.choices, default=Estado.VIGENTE)
    utilizada_en = models.DateTimeField(null=True, blank=True)
    revocada_en = models.DateTimeField(null=True, blank=True)
    revocada_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related_name='+',
    )

    class Meta:
        ordering = ['-emitida_en', '-id']
        verbose_name = 'invitación'
        verbose_name_plural = 'invitaciones'
        indexes = [models.Index(fields=['estado', 'vence_en'], name='invitacion_estado_vence_idx')]

    def calcular_vencimiento(self):
        self.vence_en = self.emitida_en + timedelta(minutes=self.duracion_minutos)

    def save(self, *args, **kwargs):
        if self.vence_en is None:
            self.calcular_vencimiento()
        super().save(*args, **kwargs)

    def estado_efectivo(self, ahora=None):
        """VIGENTE, UTILIZADA, REVOCADA o VENCIDA (una VIGENTE cuyo vence_en ya pasó)."""
        ahora = ahora or timezone.now()
        if self.estado == self.Estado.VIGENTE and self.vence_en <= ahora:
            return self.VENCIDA
        return self.estado

    def __str__(self):
        return f'{self.nombre_invitado} por {self.solicitante} en {self.punto_acceso}'


class RegistroDuracion(models.Model):
    """Auditoría de cada cambio de duración: el predeterminado de un terreno (invitacion null) o una invitación."""

    # PROTECT: la auditoría no se pierde al borrar el terreno, la invitación o la cuenta.
    terreno = models.ForeignKey('terrenos.Terreno', on_delete=models.PROTECT, related_name='registros_duracion')
    invitacion = models.ForeignKey(
        Invitacion, on_delete=models.PROTECT, null=True, blank=True, related_name='registros_duracion',
    )
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='+')
    valor_anterior = models.PositiveSmallIntegerField()
    valor_nuevo = models.PositiveSmallIntegerField()
    fecha = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ['-fecha', '-id']
        verbose_name = 'registro de duración'
        verbose_name_plural = 'registros de duración'

    def __str__(self):
        objetivo = f'invitación {self.invitacion_id}' if self.invitacion_id else 'predeterminado'
        return f'{self.terreno}: {objetivo} {self.valor_anterior} -> {self.valor_nuevo} min'
