from datetime import date
import re

import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import IntegrityError
from django.db.models import Prefetch, Q
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from apps.clinico.models import RecordatorioMascota
from apps.directorio.forms import MascotaForm, VacunacionForm
from apps.usuarios.permissions import modulo_requerido
from .models import Dueno, Mascota
from .recurrencia import NIVEL_POR_CLAVE, TODOS_LOS_NIVELES, refrescar_duenos


def _validar_dueno(nombre, telefono, direccion, correo):
    """
    Revisa en el servidor los datos del propietario (el navegador también los
    pide, pero esa revisión se puede saltar). Devuelve (telefono_limpio, errores).
    """
    errores = []
    if not nombre:
        errores.append('El nombre del propietario es obligatorio.')
    elif len(nombre) > 150:
        errores.append('El nombre no puede tener más de 150 caracteres.')

    telefono_limpio = re.sub(r'[\s\-().]', '', telefono)
    if not telefono_limpio:
        errores.append('El teléfono es obligatorio.')
    elif not re.fullmatch(r'\+?\d{7,15}', telefono_limpio):
        errores.append('El teléfono solo debe tener números (entre 7 y 15 dígitos). Ejemplo: 3001234567.')

    if not direccion:
        errores.append('La dirección es obligatoria.')
    elif len(direccion) > 255:
        errores.append('La dirección no puede tener más de 255 caracteres.')

    if correo:
        try:
            validate_email(correo)
        except ValidationError:
            errores.append('El correo no es válido. Ejemplo: propietario@email.com.')
    return telefono_limpio, errores



@login_required
@modulo_requerido('directorio')
def registrar_dueno(request):
    if request.method == 'POST':
        nombre = request.POST.get('nombre', '').strip()
        telefono = request.POST.get('telefono', '').strip()
        direccion = request.POST.get('direccion', '').strip()
        correo = request.POST.get('correo', '').strip()

        telefono, errores = _validar_dueno(nombre, telefono, direccion, correo)
        if errores:
            for error in errores:
                messages.error(request, error)
            return render(request, 'directorio/dueno_form.html', {
                'nombre': nombre,
                'telefono': telefono,
                'direccion': direccion,
                'correo': correo,
            })

        try:
            dueno = Dueno(
                nombre_completo=nombre,
                telefono=telefono,
                direccion=direccion,
            )
            if hasattr(dueno, 'correo'):
                dueno.correo = correo
            dueno.save()

            messages.success(request, '¡Dueño registrado con éxito!')
            return redirect('registrar_dueno')

        except IntegrityError:
            messages.error(
                request,
                f"Error [ERR-001]: El número de teléfono '{telefono}' ya está registrado. "
                "Causa: el teléfono debe ser único. Solución: verifica el número o usa uno diferente."
            )
            return render(request, 'directorio/dueno_form.html', {
                'nombre': nombre,
                'telefono': telefono,
                'direccion': direccion,
                'correo': correo,
            })

    return render(request, 'directorio/dueno_form.html')


@login_required
@modulo_requerido('directorio')
def editar_dueno(request, dueno_id):
    """
    SW-02 / RF04 / PB-06: Edición de propietarios.
    Actualiza nombre, teléfono, dirección y correo verificando unicidad de teléfono.
    """
    dueno = get_object_or_404(Dueno, pk=dueno_id)

    if request.method == 'POST':
        nombre = request.POST.get('nombre', '').strip()
        telefono = request.POST.get('telefono', '').strip()
        direccion = request.POST.get('direccion', '').strip()
        correo = request.POST.get('correo', '').strip()

        telefono, errores = _validar_dueno(nombre, telefono, direccion, correo)
        if errores:
            for error in errores:
                messages.error(request, error)
            return render(request, 'directorio/dueno_form.html', {
                'dueno': dueno,
                'nombre': nombre,
                'telefono': telefono,
                'direccion': direccion,
                'correo': correo,
                'es_edicion': True,
            })

        try:
            dueno.nombre_completo = nombre
            dueno.telefono = telefono
            dueno.direccion = direccion
            if hasattr(dueno, 'correo'):
                dueno.correo = correo
            dueno.save()

            messages.success(request, '¡Propietario actualizado con éxito!')
            return redirect('buscar_directorio')

        except IntegrityError:
            messages.error(
                request,
                f"Error: El número de teléfono '{telefono}' ya está registrado con otro propietario. Debe ser único."
            )
            return render(request, 'directorio/dueno_form.html', {
                'dueno': dueno,
                'nombre': nombre,
                'telefono': telefono,
                'direccion': direccion,
                'correo': correo,
                'es_edicion': True,
            })

    refrescar_duenos([dueno])   # PB-18: nivel y visitas al día
    return render(request, 'directorio/dueno_form.html', {
        'dueno': dueno,
        'nombre': dueno.nombre_completo,
        'telefono': dueno.telefono,
        'direccion': dueno.direccion,
        'correo': getattr(dueno, 'correo', ''),
        'es_edicion': True,
    })


@login_required
@modulo_requerido('directorio')
def lista_duenos(request):
    """
    Listado completo y numerado de dueños registrados.
    PB-18: cada dueño lleva la insignia de su nivel de recurrencia; la leyenda
    de colores sirve también de filtro (?nivel=vip, ?nivel=frecuente, ...).
    """
    # Las visitas se cuentan en vivo (1 consulta para todos): la ventana de
    # meses avanza sola y lo guardado puede haber quedado atrasado.
    duenos = refrescar_duenos(Dueno.objects.all().order_by('id_dueno'), todos=True)

    por_nivel = {n.clave: 0 for n in TODOS_LOS_NIVELES}
    for d in duenos:
        por_nivel[d.nivel_recurrencia.clave] += 1
    leyenda = [{'nivel': n, 'total': por_nivel[n.clave]} for n in TODOS_LOS_NIVELES]

    nivel = NIVEL_POR_CLAVE.get(request.GET.get('nivel', ''))
    if nivel:
        duenos = [d for d in duenos if d.nivel_recurrencia == nivel]

    return render(request, 'directorio/lista_duenos.html', {
        'duenos': duenos,
        'leyenda': leyenda,
        'nivel_activo': nivel,
        'total_duenos': sum(por_nivel.values()),
    })


@login_required
@modulo_requerido('directorio')
def lista_mascotas(request):
    """Listado completo y numerado de mascotas registradas con su dueño."""
    mascotas = Mascota.objects.select_related('id_dueno').all().order_by('id_mascota')
    return render(request, 'directorio/lista_mascotas.html', {'mascotas': mascotas})


@login_required
@modulo_requerido('directorio')
def registrar_mascota(request):
    if request.method == 'POST':
        form = MascotaForm(request.POST)
        if form.is_valid():
            try:
                form.save()
            except IntegrityError:
                form.add_error(None, 'No se pudo guardar la mascota. El registro generado ya existe o hay un conflicto con los datos. Intenta nuevamente.')
            else:
                messages.success(request, '¡Mascota registrada con éxito!')
                return redirect('buscar_directorio')
    else:
        form = MascotaForm()

    return render(request, 'directorio/mascota_form.html', {'form': form})


@login_required
@modulo_requerido('directorio')
def editar_mascota(request, mascota_id):
    mascota = get_object_or_404(
        Mascota.objects.select_related('id_dueno'),
        id_mascota=mascota_id,
    )
    form = MascotaForm(instance=mascota)
    vacunacion_form = VacunacionForm()

    if request.method == 'POST' and 'guardar_vacunacion' in request.POST:
        vacunacion_form = VacunacionForm(request.POST)
        if vacunacion_form.is_valid():
            antecedente = vacunacion_form.save(commit=False)
            antecedente.mascota = mascota
            antecedente.save()
            messages.success(request, 'Antecedente de vacunación registrado.')
            return redirect('editar_mascota', mascota_id=mascota.id_mascota)
    elif request.method == 'POST':
        form = MascotaForm(request.POST, instance=mascota)
        if form.is_valid():
            try:
                form.save()
            except IntegrityError:
                form.add_error(
                    None,
                    'No se pudo actualizar la mascota por un conflicto con los datos. Intenta nuevamente.',
                )
            else:
                messages.success(request, '¡Mascota actualizada con éxito!')
                return redirect('editar_mascota', mascota_id=mascota.id_mascota)

    return render(request, 'directorio/mascota_form.html', {
        'form': form,
        'mascota': mascota,
        'vacunacion_form': vacunacion_form,
        'antecedentes_vacunacion': mascota.antecedentes_vacunacion.all(),
    })


def _serializar_recordatorio(r):
    return {
        'id': r.pk,
        'periodicidad_dias': r.periodicidad_dias,
        'periodicidad_texto': r.get_periodicidad_dias_display(),
        'fecha_inicio': r.fecha_inicio.isoformat(),
        'fecha_inicio_fmt': r.fecha_inicio.strftime('%d/%m/%Y'),
        'observacion': r.observacion,
    }


@login_required
@modulo_requerido('directorio')
def buscar_directorio(request):
    q = request.GET.get('q', '').strip()
    duenos = Dueno.objects.none()
    mascotas = []

    if q:
        duenos = Dueno.objects.filter(
            Q(nombre_completo__icontains=q) | Q(telefono__icontains=q)
        ).order_by('nombre_completo')[:20]
        duenos = refrescar_duenos(duenos)   # PB-18: nivel al día (1 consulta)

        activos_qs = RecordatorioMascota.objects.filter(activo=True).order_by('fecha_inicio', '-pk')
        mascotas = list(
            Mascota.objects.select_related('id_dueno')
            .prefetch_related(Prefetch('recordatorios_personalizados', queryset=activos_qs, to_attr='recordatorios_activos'))
            .filter(
                Q(nombre__icontains=q)
                | Q(id_dueno__nombre_completo__icontains=q)
                | Q(id_dueno__telefono__icontains=q)
            )
            .order_by('nombre')[:20]
        )

    es_ajax = request.headers.get('X-Requested-With') == 'XMLHttpRequest'
    if es_ajax:
        return JsonResponse({
            'duenos': [
                {
                    'id': d.id_dueno,
                    'nombre_completo': d.nombre_completo,
                    'telefono': d.telefono,
                    'direccion': d.direccion,
                    'url_edicion': reverse('editar_dueno', args=[d.id_dueno]),
                    'numero_visitas': d.numero_visitas,
                    'nivel': d.nivel_recurrencia.como_dict(),
                }
                for d in duenos
            ],
            'mascotas': [
                {
                    'id': m.id_mascota,
                    'nombre': m.nombre,
                    'especie': m.get_especie_display(),
                    'avatar_url': m.avatar_url,
                    'dueno_nombre': m.id_dueno.nombre_completo,
                    'dueno_telefono': m.id_dueno.telefono,
                    'url_edicion': reverse('editar_mascota', args=[m.id_mascota]),
                    'url_historial_clinico': reverse(
                        'clinico:historial_clinico',
                        args=[m.id_mascota],
                    ),
                    'url_agregar_recordatorio': reverse(
                        'agregar_recordatorio_mascota',
                        args=[m.id_mascota],
                    ),
                    'url_quitar_recordatorios': reverse(
                        'quitar_recordatorios_mascota',
                        args=[m.id_mascota],
                    ),
                    'recordatorios': [_serializar_recordatorio(r) for r in m.recordatorios_activos],
                }
                for m in mascotas
            ],
        })

    return render(
        request,
        'directorio/buscar.html',
        {
            'q': q,
            'duenos': duenos,
            'mascotas': mascotas,
            'periodicidades': RecordatorioMascota.PERIODICIDAD_CHOICES,
            'hoy_iso': timezone.localdate().isoformat(),
        },
    )


@login_required
@modulo_requerido('directorio')
@require_POST
def agregar_recordatorio_mascota(request, mascota_id):
    mascota = get_object_or_404(Mascota.objects.select_related('id_dueno'), id_mascota=mascota_id)
    es_ajax = request.headers.get('X-Requested-With') == 'XMLHttpRequest'

    valores_validos = {v for v, _ in RecordatorioMascota.PERIODICIDAD_CHOICES}
    try:
        periodicidad = int((request.POST.get('periodicidad_dias') or '').strip())
    except ValueError:
        periodicidad = None
    if periodicidad not in valores_validos:
        error = 'Selecciona una periodicidad válida (Cada día, Cada 7 días, Cada 15 días o Cada mes).'
        if es_ajax:
            return JsonResponse({'ok': False, 'error': error}, status=400)
        messages.error(request, error)
        return redirect(f"{reverse('buscar_directorio')}?q={request.POST.get('q', '')}")

    fecha_texto = (request.POST.get('fecha_inicio') or '').strip()
    try:
        fecha_inicio = date.fromisoformat(fecha_texto) if fecha_texto else timezone.localdate()
    except ValueError:
        error = 'Indica una fecha de comienzo válida.'
        if es_ajax:
            return JsonResponse({'ok': False, 'error': error}, status=400)
        messages.error(request, error)
        return redirect(f"{reverse('buscar_directorio')}?q={request.POST.get('q', '')}")

    observacion = (request.POST.get('observacion') or '').strip()
    if not observacion:
        error = 'Escribe la observación con el motivo y la información del recordatorio.'
        if es_ajax:
            return JsonResponse({'ok': False, 'error': error}, status=400)
        messages.error(request, error)
        return redirect(f"{reverse('buscar_directorio')}?q={request.POST.get('q', '')}")

    rec = RecordatorioMascota.objects.create(
        mascota=mascota,
        periodicidad_dias=periodicidad,
        fecha_inicio=fecha_inicio,
        observacion=observacion,
        creado_por=request.user,
    )
    mensaje = (
        f'Recordatorio añadido para {mascota.nombre} ({rec.get_periodicidad_dias_display()}, '
        f'desde el {fecha_inicio:%d/%m/%Y}).'
    )
    if es_ajax:
        return JsonResponse({'ok': True, 'mensaje': mensaje, 'recordatorio': _serializar_recordatorio(rec)})
    messages.success(request, mensaje)
    q = (request.POST.get('q') or mascota.nombre).strip()
    return redirect(f"{reverse('buscar_directorio')}?q={q}")


@login_required
@modulo_requerido('directorio')
@require_POST
def quitar_recordatorios_mascota(request, mascota_id):
    mascota = get_object_or_404(Mascota, id_mascota=mascota_id)
    es_ajax = request.headers.get('X-Requested-With') == 'XMLHttpRequest'
    rec_id = (request.POST.get('recordatorio_id') or '').strip()

    qs = RecordatorioMascota.objects.filter(mascota=mascota, activo=True)
    if rec_id.isdigit():
        eliminados = qs.filter(pk=int(rec_id)).update(activo=False)
        mensaje = (
            f'Recordatorio quitado de {mascota.nombre}.'
            if eliminados
            else f'Ese recordatorio ya no estaba activo para {mascota.nombre}.'
        )
    else:
        eliminados = qs.update(activo=False)
        if eliminados:
            mensaje = f'Se quitaron {eliminados} recordatorio{"s" if eliminados != 1 else ""} de {mascota.nombre}.'
        else:
            mensaje = f'{mascota.nombre} no tenía recordatorios activos para quitar.'

    if es_ajax:
        return JsonResponse({'ok': True, 'eliminados': eliminados, 'mensaje': mensaje})
    messages.success(request, mensaje)
    q = (request.POST.get('q') or mascota.nombre).strip()
    return redirect(f"{reverse('buscar_directorio')}?q={q}")


@login_required
@modulo_requerido('directorio')
def autocomplete_duenos(request):
    q = request.GET.get('q', '').strip()
    resultados = []
    if q:
        duenos = Dueno.objects.filter(
            Q(nombre_completo__icontains=q) | Q(telefono__icontains=q)
        ).order_by('nombre_completo')[:15]
        for d in duenos:
            texto = f"{d.nombre_completo} ({d.telefono})" if d.telefono else d.nombre_completo
            resultados.append({
                'id': d.id_dueno,
                'texto': texto,
            })
    return JsonResponse({'resultados': resultados})


@login_required
@modulo_requerido('directorio')
def exportar_directorio_excel(request):
    """
    Genera y descarga un archivo Excel (.xlsx) con dos pestañas: Dueños y Mascotas.
    """
    wb = openpyxl.Workbook()

    header_font = Font(name='Calibri', size=11, bold=True, color='FFFFFF')
    header_fill = PatternFill(start_color='1E1B2E', end_color='1E1B2E', fill_type='solid')
    header_alignment = Alignment(horizontal='center', vertical='center')

    # Pestaña 1: Dueños
    ws_duenos = wb.active
    ws_duenos.title = "Dueños"

    headers_duenos = ["#", "ID Dueño", "Nombre Completo", "Teléfono", "Dirección", "Correo Electrónico"]
    ws_duenos.append(headers_duenos)

    for col_num, header in enumerate(headers_duenos, 1):
        cell = ws_duenos.cell(row=1, column=col_num)
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = header_alignment

    duenos = Dueno.objects.all().order_by('id_dueno')
    for idx, d in enumerate(duenos, 1):
        correo = getattr(d, 'correo', '') or '-'
        ws_duenos.append([
            idx,
            d.id_dueno,
            d.nombre_completo,
            d.telefono,
            d.direccion or '-',
            correo,
        ])

    for col in ws_duenos.columns:
        max_len = max(len(str(cell.value or '')) for cell in col)
        col_letter = get_column_letter(col[0].column)
        ws_duenos.column_dimensions[col_letter].width = max(max_len + 4, 12)

    # Pestaña 2: Mascotas
    ws_mascotas = wb.create_sheet(title="Mascotas")

    headers_mascotas = ["#", "ID Mascota", "Nombre Mascota", "Especie", "Raza", "Propietario", "Teléfono Propietario"]
    ws_mascotas.append(headers_mascotas)

    for col_num, header in enumerate(headers_mascotas, 1):
        cell = ws_mascotas.cell(row=1, column=col_num)
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = header_alignment

    mascotas = Mascota.objects.select_related('id_dueno').all().order_by('id_mascota')
    for idx, m in enumerate(mascotas, 1):
        especie_str = m.get_especie_display() if hasattr(m, 'get_especie_display') else str(m.especie)
        ws_mascotas.append([
            idx,
            m.id_mascota,
            m.nombre,
            especie_str,
            m.raza or '-',
            m.id_dueno.nombre_completo if m.id_dueno else '-',
            m.id_dueno.telefono if m.id_dueno else '-',
        ])

    for col in ws_mascotas.columns:
        max_len = max(len(str(cell.value or '')) for cell in col)
        col_letter = get_column_letter(col[0].column)
        ws_mascotas.column_dimensions[col_letter].width = max(max_len + 4, 12)

    response = HttpResponse(
        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    )
    response['Content-Disposition'] = 'attachment; filename="Directorio_PradosPets.xlsx"'
    wb.save(response)
    return response


@login_required
@modulo_requerido('directorio')
def exportar_duenos_excel(request):
    """
    Genera y descarga un archivo Excel exclusivo para la lista de Dueños.
    """
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Dueños"

    header_font = Font(name='Calibri', size=11, bold=True, color='FFFFFF')
    header_fill = PatternFill(start_color='6366F1', end_color='6366F1', fill_type='solid')

    headers = ["#", "ID Dueño", "Nombre Completo", "Teléfono", "Dirección", "Correo Electrónico"]
    ws.append(headers)

    for col_num, header in enumerate(headers, 1):
        cell = ws.cell(row=1, column=col_num)
        cell.font = header_font
        cell.fill = header_fill

    duenos = Dueno.objects.all().order_by('id_dueno')
    for idx, d in enumerate(duenos, 1):
        ws.append([
            idx,
            d.id_dueno,
            d.nombre_completo,
            d.telefono,
            d.direccion or '-',
            getattr(d, 'correo', '') or '-',
        ])

    for col in ws.columns:
        max_len = max(len(str(cell.value or '')) for cell in col)
        ws.column_dimensions[get_column_letter(col[0].column)].width = max(max_len + 4, 12)

    response = HttpResponse(content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
    response['Content-Disposition'] = 'attachment; filename="Listado_Duenos_PradosPets.xlsx"'
    wb.save(response)
    return response


@login_required
@modulo_requerido('directorio')
def exportar_mascotas_excel(request):
    """
    Genera y descarga un archivo Excel exclusivo para la lista de Mascotas.
    """
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Mascotas"

    header_font = Font(name='Calibri', size=11, bold=True, color='FFFFFF')
    header_fill = PatternFill(start_color='10B981', end_color='10B981', fill_type='solid')

    headers = ["#", "ID Mascota", "Nombre Mascota", "Especie", "Raza", "Propietario", "Teléfono Propietario"]
    ws.append(headers)

    for col_num, header in enumerate(headers, 1):
        cell = ws.cell(row=1, column=col_num)
        cell.font = header_font
        cell.fill = header_fill

    mascotas = Mascota.objects.select_related('id_dueno').all().order_by('id_mascota')
    for idx, m in enumerate(mascotas, 1):
        ws.append([
            idx,
            m.id_mascota,
            m.nombre,
            m.get_especie_display() if hasattr(m, 'get_especie_display') else str(m.especie),
            m.raza or '-',
            m.id_dueno.nombre_completo if m.id_dueno else '-',
            m.id_dueno.telefono if m.id_dueno else '-',
        ])

    for col in ws.columns:
        max_len = max(len(str(cell.value or '')) for cell in col)
        ws.column_dimensions[get_column_letter(col[0].column)].width = max(max_len + 4, 12)

    response = HttpResponse(content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
    response['Content-Disposition'] = 'attachment; filename="Listado_Mascotas_PradosPets.xlsx"'
    wb.save(response)
    return response