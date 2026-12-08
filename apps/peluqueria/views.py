import re
from datetime import datetime, timedelta

from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.core import signing
from django.db import transaction
from django.db.models import Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.text import slugify
from django.views.decorators.http import require_POST

from apps.agendamiento.recomendaciones import RECOMENDACIONES_PELUQUERIA
from apps.directorio.avatares_mascotas import AVATARES_GATO, AVATARES_PERRO, avatar_data_uri
from apps.directorio.models import Mascota
from apps.inventario.services import StockInsuficiente, avisos_stock_bajo
from apps.usuarios.permissions import filtro_groomers, modulo_requerido, rol_requerido
from config.marca import contexto_marca
from config.pdf import render_pdf

from . import confirmacion
from .cancelacion import CancelacionNoPermitida, cancelar_cita_peluqueria, puede_cancelar
from .insumos import descontar_insumos_cita, vista_previa
from .models import CitaPeluqueria, GuiaPrecioPeluqueria

Usuario = get_user_model()

# Mismos roles que ven «Peluquería» en el menú lateral.
# Permiso por módulo configurable en cada rol.

# Cuándo recordar el próximo baño (pantalla Recordatorios). Por defecto, 1 mes.
INTERVALOS_BANO = [
    (7, 'En 1 semana'),
    (15, 'En 15 días'),
    (30, 'En 1 mes'),
    (45, 'En 45 días'),
    (60, 'En 2 meses'),
]

# Duración sugerida del servicio según el tamaño de la mascota (minutos).
DURACION_POR_TAMANO = {'PEQUENO': 60, 'MEDIANO': 90, 'GRANDE': 120}

# Duraciones que se pueden elegir en el formulario (minutos). Es la única lista que
# acepta el servidor: lo que se ve en pantalla es exactamente lo que se guarda y sale en el PDF.
DURACIONES_PERMITIDAS = (30, 45, 60, 75, 90, 105, 120, 150, 180)

# Tope del precio en COP: evita desbordar el campo entero y errores de digitación (ceros de más).
PRECIO_MAXIMO = 99_999_999


def _etiqueta_duracion(minutos):
    """45 -> '45 minutos', 60 -> '1 hora', 90 -> '1 h 30 min', 120 -> '2 horas'."""
    horas, resto = divmod(minutos, 60)
    if not horas:
        return f'{resto} minutos'
    if not resto:
        return '1 hora' if horas == 1 else f'{horas} horas'
    return f'{horas} h {resto} min'


OPCIONES_DURACION = [(m, _etiqueta_duracion(m)) for m in DURACIONES_PERMITIDAS]


def _duracion_por_defecto(tamano):
    """Duración sugerida (minutos) para el tamaño de la mascota; 60 si no tiene tamaño."""
    return DURACION_POR_TAMANO.get((tamano or 'pequeno').upper(), 60)


def _mascota_a_dict(m):
    """Datos de la mascota que consume el buscador (JS) de la plantilla."""
    return {
        'id':              m.id_mascota,
        'nombre':          m.nombre,
        'especie':         m.especie,
        'especie_display': m.get_especie_display(),
        'raza':            m.raza or 'No especificada',
        'tamano':          m.tamano,
        'tamano_display':  m.get_tamano_display() if m.tamano else '',
        'dueno':           m.id_dueno.nombre_completo,
        'telefono':        m.id_dueno.telefono,
    }


def _formatear_precio(valor):
    try:
        if isinstance(valor, str):
            valor = float(valor.replace('$', '').replace(' COP', '').replace('.', ''))
        return '$' + f'{valor:,.0f}'.replace(',', '.') + ' COP'
    except (ValueError, TypeError):
        return str(valor)


def _parsear_precio(texto):
    """'$50.000 COP' -> 50000. Devuelve 0 si el texto no trae ningún dígito."""
    digitos = re.sub(r'\D', '', texto or '')
    return int(digitos) if digitos else 0


def _parsear_fecha_hora(texto):
    """Convierte el texto del formulario en datetime con zona horaria, o None."""
    for fmt in ('%Y-%m-%dT%H:%M', '%Y-%m-%d %H:%M:%S', '%Y-%m-%d %H:%M'):
        try:
            naive = datetime.strptime((texto or '').strip(), fmt)
        except ValueError:
            continue
        return timezone.make_aware(naive, timezone.get_current_timezone())
    return None


def _groomer_ocupado(groomer, inicio, duracion_min):
    """True si el groomer ya tiene una cita que se cruza con [inicio, inicio+duración)."""
    fin = inicio + timedelta(minutes=duracion_min)
    # Solo se revisan las citas que pueden cruzarse (±1 día alcanza: máx. 3 h por cita)
    # Las canceladas no ocupan el horario (PB-11: al cancelar, la franja queda libre)
    candidatas = CitaPeluqueria.objects.filter(
        groomer=groomer,
        fecha_hora__gte=inicio - timedelta(days=1),
        fecha_hora__lt=fin,
    ).exclude(estado='Cancelada')
    for c in candidatas:
        c_fin = c.fecha_hora + timedelta(minutes=c.duracion_estimada_min or 60)
        if c.fecha_hora < fin and inicio < c_fin:
            return True
    return False


def _guardar_borrador(request, mascota=None):
    """Guarda en sesión lo que el usuario escribió, para devolverlo al formulario si algo falla."""
    request.session['peluqueria_borrador'] = {
        'mascota':       _mascota_a_dict(mascota) if mascota else None,
        'servicio':      request.POST.get('servicio', ''),
        'condicion_pelaje': request.POST.get('condicion_pelaje', ''),
        'intervalo_recordatorio_dias': request.POST.get('intervalo_recordatorio_dias', ''),
        'groomer_id':    request.POST.get('groomer_id', ''),
        'fecha_hora':    request.POST.get('fecha_hora', ''),
        'duracion_min':  request.POST.get('duracion_min', ''),
        'precio':        request.POST.get('precio', ''),
        'medio_pago':    request.POST.get('medio_pago', 'EFECTIVO'),
        'observaciones': request.POST.get('observaciones', ''),
    }


def _rechazar(request, mensaje, mascota=None):
    """Muestra el error, conserva lo escrito y vuelve al formulario."""
    messages.error(request, mensaje)
    _guardar_borrador(request, mascota)
    return redirect('peluqueria:panel_peluqueria')


@login_required
@modulo_requerido('peluqueria')
def panel_peluqueria(request):

    groomers = Usuario.objects.filter(
        filtro_groomers(), estado='activo'
    ).order_by('nombre_completo')

    # Tras guardar, la página se recarga (con el mensaje de éxito visible) y
    # el navegador descarga el comprobante a partir de este enlace.
    descargar_url = None
    cita_creada = None
    whatsapp_cliente = pdf_cliente_url = ''
    descargar = request.GET.get('descargar', '')
    if descargar.isdigit():
        cita_creada = (CitaPeluqueria.objects.select_related('groomer', 'mascota__id_dueno')
                       .filter(pk=int(descargar)).first())
        if cita_creada:
            descargar_url = reverse('peluqueria:comprobante_pdf', args=[cita_creada.pk])
            whatsapp_cliente = confirmacion.enlace_whatsapp_cita(
                request, cita_creada, _formatear_precio(cita_creada.precio))
            pdf_cliente_url = confirmacion.url_publica(request, cita_creada)

    return render(request, 'peluqueria/agendar_peluqueria.html', {
        'groomers': groomers,
        'opciones_duracion': OPCIONES_DURACION,
        'servicios': CitaPeluqueria.SERVICIO_CHOICES,
        'medios_pago': CitaPeluqueria.MEDIOS_PAGO,
        'intervalos_bano': INTERVALOS_BANO,
        'descargar_url': descargar_url,
        'cita_creada': cita_creada,
        'whatsapp_cliente': whatsapp_cliente,
        'pdf_cliente_url': pdf_cliente_url,
        'comision_formateada': (
            _formatear_precio(cita_creada.comision_groomer) if cita_creada else None
        ),
        'ahora_min': timezone.localtime().strftime('%Y-%m-%dT%H:%M'),
        'borrador': request.session.pop('peluqueria_borrador', None),
        'insumos_previa': vista_previa(),
    })


@login_required
@modulo_requerido('peluqueria')
def buscar_mascota(request):
    """AJAX: busca mascotas y devuelve especie/tipo."""
    q = request.GET.get('q', '').strip()
    resultados = []
    if len(q) >= 2:
        mascotas = Mascota.objects.select_related('id_dueno').filter(
            Q(nombre__icontains=q)
            | Q(id_dueno__nombre_completo__icontains=q)
            | Q(id_dueno__telefono__icontains=q)
            | Q(codigo_mascota__icontains=q)
        )[:10]
        resultados = [_mascota_a_dict(m) for m in mascotas]
    return JsonResponse(resultados, safe=False)


@login_required
@modulo_requerido('peluqueria')
def guardar_cita(request):
    if request.method != 'POST':
        return redirect('peluqueria:panel_peluqueria')

    # 1. Mascota: debe existir en el directorio
    mascota = None
    mascota_id = (request.POST.get('mascota_id') or '').strip()
    if mascota_id.isdigit():
        mascota = Mascota.objects.select_related('id_dueno').filter(id_mascota=int(mascota_id)).first()
    if mascota is None:
        return _rechazar(
            request,
            'Debes buscar y seleccionar una mascota de la lista desplegable antes de agendar.',
        )

    # 2. Servicio: solo los que ofrece la peluquería
    servicio = (request.POST.get('servicio') or '').strip()
    if servicio not in dict(CitaPeluqueria.SERVICIO_CHOICES):
        return _rechazar(request, 'Selecciona un tipo de servicio válido.', mascota)

    # 3. Condición del pelaje: debe quedar registrada con la atención.
    condicion_pelaje = (request.POST.get('condicion_pelaje') or '').strip()
    if not condicion_pelaje:
        return _rechazar(request, 'Describe la condición del pelaje de la mascota.', mascota)
    if len(condicion_pelaje) > 100:
        return _rechazar(request, 'La condición del pelaje no puede superar 100 caracteres.', mascota)

    # 4. Groomer: debe ser un usuario activo con rol de groomer
    groomer = None
    groomer_id = (request.POST.get('groomer_id') or '').strip()
    if groomer_id.isdigit():
        groomer = Usuario.objects.filter(
            filtro_groomers(), pk=int(groomer_id), estado='activo'
        ).first()
    if groomer is None:
        return _rechazar(request, 'Selecciona un groomer activo para la cita.', mascota)

    # 5. Fecha y hora (con zona horaria) y que no sea pasada
    fecha_hora = _parsear_fecha_hora(request.POST.get('fecha_hora'))
    if fecha_hora is None:
        return _rechazar(request, 'Indica una fecha y hora válidas para la cita.', mascota)
    if fecha_hora < timezone.now():
        return _rechazar(
            request,
            'No se pueden agendar citas de peluquería en fechas u horas pasadas.',
            mascota,
        )

    # 6. Duración: la que eligió el usuario (si es válida); si no eligió, la sugerida por tamaño
    duracion_txt = (request.POST.get('duracion_min') or '').strip()
    if duracion_txt:
        if not duracion_txt.isdigit() or int(duracion_txt) not in DURACIONES_PERMITIDAS:
            return _rechazar(request, 'La duración elegida no es válida.', mascota)
        duracion_min = int(duracion_txt)
    else:
        duracion_min = _duracion_por_defecto(mascota.tamano)

    # 7. Precio ingresado manualmente: número entero de pesos, mayor que cero
    precio = _parsear_precio(request.POST.get('precio'))
    if precio <= 0:
        return _rechazar(request, 'Ingresa el precio del servicio (debe ser mayor a $0).', mascota)
    if precio > PRECIO_MAXIMO:
        return _rechazar(
            request,
            f'El precio no puede superar {_formatear_precio(PRECIO_MAXIMO)}.',
            mascota,
        )

    # 7b. Método de pago (Transferencia, Nequi o Efectivo; por defecto Efectivo si no se envía)
    medio_pago = (request.POST.get('medio_pago') or 'EFECTIVO').strip()
    if medio_pago not in dict(CitaPeluqueria.MEDIOS_PAGO):
        return _rechazar(
            request,
            'Selecciona un método de pago válido (Transferencia, Nequi o Efectivo).',
            mascota,
        )

    # 8. El groomer no puede tener dos citas que se crucen
    if _groomer_ocupado(groomer, fecha_hora, duracion_min):
        return _rechazar(
            request,
            f'{groomer.nombre_completo} ya tiene una cita de peluquería que se cruza con ese '
            'horario. Elige otra hora u otro groomer.',
            mascota,
        )

    # 9. PB-17: se crea la cita y se descuentan sus insumos en una sola operación.
    #    Si un insumo no alcanza, no se agenda nada y se explica cuál falta.
    try:
        with transaction.atomic():
            cita, movimientos = _crear_cita_con_insumos(request, mascota, servicio, fecha_hora,
                                                        duracion_min, precio, groomer,
                                                        condicion_pelaje, medio_pago)
    except StockInsuficiente as error:
        return _rechazar(
            request,
            f'{error} Repón el producto en Inventario o ajusta los insumos del servicio antes de agendar.',
            mascota,
        )

    # Mostrar el mensaje de éxito y redireccionar pasando el parámetro ?descargar=ID
    messages.success(request, f'Cita agendada exitosamente para {mascota.nombre}.')
    if movimientos:
        messages.info(request, 'Se descontó del inventario: '
                      + ', '.join(f'{m.cantidad} × {m.producto.nombre}' for m in movimientos) + '.')
    for aviso in avisos_stock_bajo(movimientos):
        messages.warning(request, aviso)
    return redirect(reverse('peluqueria:panel_peluqueria') + f'?descargar={cita.pk}')


def _crear_cita_con_insumos(
    request, mascota, servicio, fecha_hora, duracion_min, precio, groomer, condicion_pelaje,
    medio_pago='EFECTIVO',
):
    extra = {}
    intervalo = (request.POST.get('intervalo_recordatorio_dias') or '').strip()
    if servicio == 'BANO' and intervalo.isdigit() and 1 <= int(intervalo) <= 3650:
        extra['intervalo_recordatorio_dias'] = int(intervalo)
    cita = CitaPeluqueria.objects.create(
        **extra,
        mascota=mascota,
        nombre_mascota=mascota.nombre,
        raza=mascota.raza or 'No especificada',
        tamano=(mascota.tamano or 'pequeno').upper(),
        servicio=servicio,
        condicion_pelaje=condicion_pelaje,
        fecha_hora=fecha_hora,
        duracion_estimada_min=duracion_min,
        precio=precio,
        medio_pago=medio_pago,
        observaciones=(request.POST.get('observaciones') or '').strip(),
        groomer=groomer,
    )
    return cita, descontar_insumos_cita(cita, request.user)


@login_required
@modulo_requerido('peluqueria')
@require_POST
def cancelar_cita(request, pk):
    """
    PB-11 / RF05: cancelar una cita de peluquería desde el calendario.

    Pide el motivo (obligatorio). Puede hacerlo el administrador, el auxiliar
    o el groomer de la cita. Los insumos vuelven al inventario y el horario
    queda libre (ver cancelacion.py).
    """
    cita = get_object_or_404(CitaPeluqueria, pk=pk)
    if not puede_cancelar(request.user, cita):
        messages.error(request, 'Solo el administrador, el auxiliar o el groomer de la cita pueden cancelarla.')
        return render(request, '403.html', status=403)

    destino = request.POST.get('next', '')
    if not url_has_allowed_host_and_scheme(
        destino, allowed_hosts={request.get_host()}, require_https=request.is_secure()
    ):
        fecha = timezone.localtime(cita.fecha_hora).date().isoformat()
        destino = f"{reverse('agendamiento:calendario')}?fecha={fecha}"

    try:
        cancelar_cita_peluqueria(cita, request.POST.get('motivo_cancelacion'))
    except CancelacionNoPermitida as error:
        messages.error(request, str(error))
    else:
        messages.success(request, f'Cita de peluquería de {cita.nombre_mascota} cancelada. '
                                  'Los insumos volvieron al inventario y el horario quedó disponible.')
    return redirect(destino)


@login_required
@modulo_requerido('peluqueria')
def comprobante_pdf(request, pk):
    """Comprobante de la cita de peluquería con la marca de Prados Pets."""
    cita = get_object_or_404(CitaPeluqueria.objects.select_related('groomer', 'mascota__id_dueno'), pk=pk)

    # La mascota viene del vínculo de la cita; las citas antiguas (sin vínculo) se buscan por nombre
    mascota = cita.mascota or Mascota.objects.filter(nombre=cita.nombre_mascota).first()

    # El precio y la duración salen de lo guardado en la cita: el PDF siempre coincide con la pantalla
    duracion = cita.duracion_estimada_min or 60
    inicio = timezone.localtime(cita.fecha_hora)
    return render_pdf(request, 'peluqueria/pdf_cita.html', {
        'cita': cita,
        'mascota': mascota,
        'dueno': mascota.id_dueno if mascota else None,
        'groomer': cita.groomer,
        'inicio': inicio,
        'entrega': inicio + timedelta(minutes=duracion),
        'duracion_texto': _etiqueta_duracion(duracion),
        'precio_formateado': _formatear_precio(cita.precio) if cita.precio else 'Valor no especificado',
        'recomendaciones': RECOMENDACIONES_PELUQUERIA,
    }, f'Peluqueria_{cita.pk:05d}_{slugify(cita.nombre_mascota)}')

def confirmacion_cliente(request, token):
    """
    PDF de confirmación para el dueño de la mascota. Público: se entra con el
    enlace firmado que se manda por WhatsApp (no pide iniciar sesión).
    """
    try:
        pk = confirmacion.cita_desde_token(token)
    except signing.BadSignature:
        return render(request, 'peluqueria/confirmacion_no_disponible.html',
                      {'motivo': 'invalido', **contexto_marca()}, status=404)

    cita = (CitaPeluqueria.objects.select_related('groomer', 'mascota__id_dueno')
            .filter(pk=pk).first())
    if cita is None or cita.estado == 'Cancelada':
        return render(request, 'peluqueria/confirmacion_no_disponible.html',
                      {'motivo': 'cancelada' if cita else 'invalido', 'cita': cita, **contexto_marca()},
                      status=410 if cita else 404)
    if confirmacion.enlace_vencido(cita):
        return render(request, 'peluqueria/confirmacion_no_disponible.html',
                      {'motivo': 'vencido', 'cita': cita, **contexto_marca()}, status=410)

    duracion = cita.duracion_estimada_min or 60
    inicio = timezone.localtime(cita.fecha_hora)
    nombre_mascota = cita.mascota.nombre if cita.mascota else cita.nombre_mascota
    respuesta = render_pdf(request, 'peluqueria/pdf_cliente.html', {
        'cita': cita,
        'mascota': cita.mascota,
        'nombre_mascota': nombre_mascota,
        'dueno_nombre': confirmacion.nombre_corto(
            cita.mascota.id_dueno.nombre_completo if cita.mascota else ''),
        'groomer_nombre': confirmacion.nombre_corto(cita.groomer.nombre_completo) if cita.groomer else '',
        'inicio': inicio,
        'llegada': inicio - timedelta(minutes=10),
        'entrega': inicio + timedelta(minutes=duracion),
        'duracion_texto': _etiqueta_duracion(duracion),
        'precio_formateado': _formatear_precio(cita.precio) if cita.precio else 'Por confirmar',
        'codigo_reserva': confirmacion.codigo_reserva(cita),
        'proximo_bano': confirmacion.proximo_bano(cita),
        'antes_de_venir': confirmacion.ANTES_DE_VENIR,
    }, f'Confirmacion_{confirmacion.codigo_reserva(cita)}_{slugify(nombre_mascota)}', descargar=False)
    # El enlace es privado: que no lo guarden cachés compartidas ni buscadores.
    respuesta['Cache-Control'] = 'private, no-store'
    respuesta['X-Robots-Tag'] = 'noindex, nofollow'
    return respuesta


# ===========================================================================
# Guía visual de precios y razas de peluquería
# ===========================================================================

RECARGOS_PELAJE_GUIA = (
    ('Pelaje normal / corto', 'Sin recargo', 'Manto desenredado y en buen estado.'),
    ('Nudos leves', '+$5.000 a $10.000', 'Requiere cepillado y acondicionador extra.'),
    ('Muy enredado / motas', '+$15.000 a $25.000', 'Desenredo prolongado o rapado sanitario.'),
    ('Doble capa / deslanado', '+$15.000 a $30.000', 'Husky, Samoyedo, Golden, Pastor Alemán, Pomerania.'),
    ('Baño medicado / antipulgas', '+$10.000 a $15.000', 'Con champú dermatológico o antiparasitario.'),
)


@login_required
@modulo_requerido('guia_peluqueria')
def guia_precios(request):
    """Guía visual de referencia de razas, tamaños, tiempos y tarifas de peluquería."""
    todos = list(GuiaPrecioPeluqueria.objects.all())
    por_categoria = {clave: [] for clave, _ in GuiaPrecioPeluqueria.CATEGORIA_CHOICES}
    for item in todos:
        por_categoria.setdefault(item.categoria, []).append(item)

    secciones = [
        {'clave': clave, 'titulo': titulo, 'items': por_categoria.get(clave, [])}
        for clave, titulo in GuiaPrecioPeluqueria.CATEGORIA_CHOICES
    ]
    avatares_disponibles = [
        {'clave': a.clave, 'nombre': f'{a.nombre} (Perro)', 'url': avatar_data_uri(a.clave, 'perro')}
        for a in AVATARES_PERRO
    ] + [
        {'clave': a.clave, 'nombre': f'{a.nombre} (Gato)', 'url': avatar_data_uri(a.clave, 'gato')}
        for a in AVATARES_GATO
    ]
    return render(request, 'peluqueria/guia_precios.html', {
        'secciones': secciones,
        'total_tarifas': len(todos),
        'categorias': GuiaPrecioPeluqueria.CATEGORIA_CHOICES,
        'recargos_pelaje': RECARGOS_PELAJE_GUIA,
        'avatares_disponibles': avatares_disponibles,
        'es_admin': request.user.es_administrador,
    })


@login_required
@rol_requerido('administrador')
@require_POST
def guia_precios_guardar(request):
    item_id = (request.POST.get('item_id') or '').strip()
    categoria = (request.POST.get('categoria') or 'PEQUENO').strip()
    if categoria not in dict(GuiaPrecioPeluqueria.CATEGORIA_CHOICES):
        messages.error(request, 'Categoría de tamaño no válida.')
        return redirect('peluqueria:guia_precios')

    raza = (request.POST.get('raza') or '').strip()
    if not raza:
        messages.error(request, 'Escribe el nombre de la raza o grupo.')
        return redirect('peluqueria:guia_precios')

    def _entero(campo, defecto=0):
        texto = re.sub(r'[^\d]', '', (request.POST.get(campo) or '').strip())
        if not texto:
            return defecto
        return min(int(texto), PRECIO_MAXIMO)

    avatar = (request.POST.get('avatar') or ('gato_01' if categoria == 'GATO' else 'perro_01')).strip()[:20]
    notas = (request.POST.get('notas_pelaje') or '').strip()[:200]
    duracion = max(15, min(_entero('duracion_min', 60), 300))

    datos = {
        'categoria': categoria,
        'raza': raza[:120],
        'avatar': avatar,
        'precio_bano': _entero('precio_bano', 0),
        'precio_despuntado': _entero('precio_despuntado', 0),
        'precio_completo': _entero('precio_completo', 0),
        'duracion_min': duracion,
        'notas_pelaje': notas,
    }

    if item_id.isdigit():
        item = get_object_or_404(GuiaPrecioPeluqueria, pk=int(item_id))
        for k, v in datos.items():
            setattr(item, k, v)
        item.save()
        messages.success(request, f'Tarifa de «{item.raza}» actualizada en la guía.')
    else:
        item = GuiaPrecioPeluqueria.objects.create(**datos)
        messages.success(request, f'«{item.raza}» añadida a la guía visual de precios.')

    return redirect('peluqueria:guia_precios')


@login_required
@rol_requerido('administrador')
@require_POST
def guia_precios_eliminar(request, pk):
    item = get_object_or_404(GuiaPrecioPeluqueria, pk=pk)
    nombre = item.raza
    item.delete()
    messages.success(request, f'«{nombre}» eliminada de la guía de precios.')
    return redirect('peluqueria:guia_precios')
