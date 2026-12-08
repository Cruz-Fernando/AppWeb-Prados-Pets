from decimal import Decimal

from django.conf import settings
from django.db import models
from django.core.validators import MinValueValidator

from apps.directorio.avatares_mascotas import avatar_data_uri
from apps.directorio.models import Mascota
from apps.usuarios.permissions import filtro_groomers
from config.marca import MEDIOS_PAGO as MEDIOS_PAGO_CLINICA

# Comisión del groomer sobre el precio del servicio (regla de la rama Abel).
COMISION_GROOMER_PORCENTAJE = Decimal('0.40')


class CitaPeluqueria(models.Model):
    TAMANO_CHOICES = [
        ('PEQUENO', 'Pequeño (1 - 10 kg)'),
        ('MEDIANO', 'Mediano (11 - 25 kg)'),
        ('GRANDE',  'Grande (Más de 25 kg)'),
    ]

    SERVICIO_CHOICES = [
        ('BANO',     'Solamente Baño'),
        ('CORTE',    'Corte Despuntado (Solo tijera)'),
        ('COMPLETO', 'Corte Total (Máquina y tijera)'),
    ]

    ESTADO_CHOICES = [
        ('Programada', 'Programada'),
        ('Realizada', 'Realizada'),
        ('Cancelada', 'Cancelada'),
    ]

    MEDIOS_PAGO = list(MEDIOS_PAGO_CLINICA)

    # Vínculo con la mascota del directorio (null para citas antiguas, que
    # solo guardaban el nombre como texto).
    mascota             = models.ForeignKey(
        Mascota,
        on_delete=models.SET_NULL,
        null=True, blank=True,
        related_name='citas_peluqueria',
    )
    nombre_mascota      = models.CharField(max_length=100)
    raza                = models.CharField(max_length=100)
    tamano              = models.CharField(max_length=10, choices=TAMANO_CHOICES, default='MEDIANO')
    servicio            = models.CharField(max_length=20, choices=SERVICIO_CHOICES, default='BANO')
    fecha_hora          = models.DateTimeField()
    duracion_estimada_min = models.IntegerField(default=60)
    # Precio del servicio en pesos colombianos (COP), sin decimales.
    precio              = models.PositiveIntegerField(default=0)
    medio_pago          = models.CharField(
        max_length=15,
        choices=MEDIOS_PAGO,
        default='EFECTIVO',
        verbose_name='Método de pago',
    )
    observaciones       = models.TextField(blank=True, null=True)
    # HU21-fix: groomer responsable de la cita
    groomer             = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True, blank=True,
        related_name='citas_peluqueria',
        limit_choices_to=filtro_groomers,
        verbose_name='Groomer responsable',
    )
    creado_en           = models.DateTimeField(auto_now_add=True)

    # Columnas que agregó la migración 0004_citapeluqueria_estado_and_more (rama duvan).
    # Deben estar en el modelo: la base de datos ya las tiene y "estado" no admite NULL.
    estado              = models.CharField(
        max_length=20,
        choices=ESTADO_CHOICES,
        default='Programada',
        verbose_name='Estado de la Cita',
    )
    motivo_cancelacion  = models.TextField(
        blank=True,
        null=True,
        verbose_name='Motivo de Cancelación',
    )

    # Cada cuántos días se recuerda el próximo baño (pantalla clínico › Recordatorios).
    intervalo_recordatorio_dias = models.PositiveIntegerField(
        default=30,
        validators=[MinValueValidator(1)],
        verbose_name='Intervalo de recordatorio (días)',
    )

    # Columnas que agregó la migración 0007 de la rama Abel. La base compartida
    # (Supabase) ya las tiene y NO admiten NULL: si faltan en el modelo, guardar
    # una cita de peluquería da error 500 (IntegrityError en condicion_pelaje).
    condicion_pelaje    = models.CharField(max_length=100, blank=True, default='')
    comision_groomer    = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal('0.00'))

    class Meta:
        verbose_name        = 'Cita de Peluquería'
        verbose_name_plural = 'Citas de Peluquería'
        ordering            = ['fecha_hora']

    def __str__(self):
        groomer_nombre = self.groomer.nombre_completo if self.groomer else 'Sin asignar'
        return f"Cita Peluquería: {self.nombre_mascota} — {self.get_servicio_display()} ({groomer_nombre})"

    @property
    def insumos_usados(self):
        """Insumos que se descontaron del inventario con esta cita (PB-17)."""
        return (self.movimientos_inventario.filter(tipo='SALIDA_PELUQUERIA')
                .select_related('producto').order_by('pk'))

    def save(self, *args, **kwargs):
        # La comisión se recalcula siempre a partir del precio.
        self.comision_groomer = Decimal(self.precio or 0) * COMISION_GROOMER_PORCENTAJE
        update_fields = kwargs.get('update_fields')
        if update_fields is not None and 'precio' in update_fields:
            kwargs['update_fields'] = set(update_fields) | {'comision_groomer'}
        super().save(*args, **kwargs)


class GuiaPrecioPeluqueria(models.Model):
    """Guía visual de precios y razas de referencia para peluquería."""

    CATEGORIA_CHOICES = [
        ('PEQUENO', 'Perros pequeños (1 – 10 kg)'),
        ('MEDIANO', 'Perros medianos (11 – 25 kg)'),
        ('GRANDE', 'Perros grandes (Más de 25 kg)'),
        ('GATO', 'Gatos'),
    ]

    categoria = models.CharField(max_length=12, choices=CATEGORIA_CHOICES, default='PEQUENO')
    raza = models.CharField(max_length=120, verbose_name='Raza o grupo')
    avatar = models.CharField(max_length=20, blank=True, default='perro_01')
    precio_bano = models.PositiveIntegerField(default=0, verbose_name='Solamente Baño (COP)')
    precio_despuntado = models.PositiveIntegerField(default=0, verbose_name='Corte Despuntado (COP)')
    precio_completo = models.PositiveIntegerField(default=0, verbose_name='Corte Total (COP)')
    duracion_min = models.PositiveSmallIntegerField(default=60, verbose_name='Duración aproximada (min)')
    notas_pelaje = models.CharField(max_length=200, blank=True, verbose_name='Notas de pelaje')
    orden = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ['orden', 'pk']
        verbose_name = 'Guía de precio de peluquería'
        verbose_name_plural = 'Guía de precios de peluquería'

    def __str__(self):
        return f'{self.raza} ({self.get_categoria_display()})'

    @property
    def avatar_url(self):
        especie = 'gato' if self.categoria == 'GATO' else 'perro'
        return avatar_data_uri(self.avatar, especie)

    @property
    def comision_bano(self):
        return int(Decimal(self.precio_bano or 0) * COMISION_GROOMER_PORCENTAJE)

    @property
    def comision_despuntado(self):
        return int(Decimal(self.precio_despuntado or 0) * COMISION_GROOMER_PORCENTAJE)

    @property
    def comision_completo(self):
        return int(Decimal(self.precio_completo or 0) * COMISION_GROOMER_PORCENTAJE)