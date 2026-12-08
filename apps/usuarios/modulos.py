"""
Catálogo único de módulos configurables por rol.

El administrador habilita o deshabilita estos módulos al crear o editar cada rol
(por ejemplo: veterinario, groomer, auxiliar o cualquier rol personalizado).
El rol «administrador» (y los superusuarios) siempre tienen acceso a todos los
módulos, incluida la gestión de usuarios y roles.
"""

from typing import NamedTuple


class Modulo(NamedTuple):
    clave: str
    nombre: str
    grupo: str
    descripcion: str


MODULOS = (
    # Directorio
    Modulo(
        "directorio",
        "Directorio (dueños y mascotas)",
        "Directorio",
        "Registrar y editar propietarios y mascotas, buscar en tiempo real y exportar a Excel.",
    ),
    # Gestión clínica y agenda
    Modulo(
        "calendario",
        "Calendario",
        "Gestión clínica y agenda",
        "Consultar la agenda diaria y semanal de consultas médicas y peluquería.",
    ),
    Modulo(
        "agendar_cita",
        "Agendar cita médica",
        "Gestión clínica y agenda",
        "Programar citas de consulta, cancelar citas médicas y descargar comprobante PDF.",
    ),
    Modulo(
        "historia_clinica",
        "Historia clínica",
        "Gestión clínica y agenda",
        "Consultar y registrar atenciones médicas, récipes y PDFs de la historia clínica.",
    ),
    Modulo(
        "hospitalizacion",
        "Hospitalización",
        "Gestión clínica y agenda",
        "Ver pacientes internados, registrar ingresos, evoluciones diarias, altas y PDFs.",
    ),
    Modulo(
        "recordatorios",
        "Recordatorios",
        "Gestión clínica y agenda",
        "Ver próximos recordatorios de vacunación y baño, marcarlos como avisados y escribir por WhatsApp.",
    ),
    Modulo(
        "peluqueria",
        "Peluquería",
        "Gestión clínica y agenda",
        "Agendar y cancelar citas de peluquería, comprobantes y confirmación por WhatsApp.",
    ),
    Modulo(
        "guia_peluqueria",
        "Guía de precios y razas",
        "Gestión clínica y agenda",
        "Guía visual de referencia de tarifas de baño, corte y razas de peluquería.",
    ),
    # Administración y finanzas
    Modulo(
        "inventario",
        "Inventario",
        "Administración y finanzas",
        "Catálogo de productos, medicamentos y servicios, kardex, entradas/salidas, carga Excel y alertas.",
    ),
    Modulo(
        "facturacion",
        "Facturación y caja",
        "Administración y finanzas",
        "Factura consolidada, cobro/anulación, PDF, movimientos de caja (ingresos y gastos) y cierre de servicios.",
    ),
    Modulo(
        "ganancias_peluqueria",
        "Ganancias de peluquería",
        "Administración y finanzas",
        "Consultar ganancias y comisiones del 40 %. Sin «Facturación y caja», cada usuario ve solo lo suyo.",
    ),
    Modulo(
        "reportes",
        "Reportes",
        "Administración y finanzas",
        "Reportes diarios, semanales y mensuales con gráficas, pronósticos, balance y PDF.",
    ),
)

MODULO_POR_CLAVE = {m.clave: m for m in MODULOS}
TODAS_LAS_CLAVES = tuple(m.clave for m in MODULOS)
CHOICES_MODULOS = [(m.clave, m.nombre) for m in MODULOS]


def modulos_agrupados():
    """Devuelve [(nombre_grupo, [Modulo, ...]), ...] preservando el orden del catálogo."""
    grupos = []
    por_grupo = {}
    for modulo in MODULOS:
        if modulo.grupo not in por_grupo:
            por_grupo[modulo.grupo] = []
            grupos.append((modulo.grupo, por_grupo[modulo.grupo]))
        por_grupo[modulo.grupo].append(modulo)
    return grupos


# Módulos iniciales para los roles conocidos cuando se crean en migraciones o pruebas
# sin especificar lista explícita, y también como plantillas rápidas en el formulario.
MODULOS_POR_DEFECTO = {
    "administrador": list(TODAS_LAS_CLAVES),
    "veterinario": [
        "directorio",
        "calendario",
        "agendar_cita",
        "historia_clinica",
        "hospitalizacion",
        "recordatorios",
        "inventario",
    ],
    "auxiliar": [
        "directorio",
        "calendario",
        "agendar_cita",
        "historia_clinica",
        "hospitalizacion",
        "recordatorios",
        "peluqueria",
        "guia_peluqueria",
        "inventario",
        "facturacion",
        "ganancias_peluqueria",
    ],
    "recepcionista": [
        "directorio",
        "calendario",
        "agendar_cita",
        "historia_clinica",
        "hospitalizacion",
        "recordatorios",
        "peluqueria",
        "guia_peluqueria",
        "inventario",
        "facturacion",
        "ganancias_peluqueria",
    ],
    "groomer": [
        "calendario",
        "recordatorios",
        "peluqueria",
        "guia_peluqueria",
        "ganancias_peluqueria",
    ],
    "domiciliario": [],
}

PLANTILLAS_ROL = (
    ("veterinario", "Veterinario", MODULOS_POR_DEFECTO["veterinario"]),
    ("groomer", "Groomer", MODULOS_POR_DEFECTO["groomer"]),
    ("auxiliar", "Auxiliar", MODULOS_POR_DEFECTO["auxiliar"]),
)


def modulos_por_defecto_para(nombre_rol):
    clave = (nombre_rol or "").strip().lower()
    return list(MODULOS_POR_DEFECTO.get(clave, []))


def normalizar_modulos(lista):
    """Filtra claves desconocidas y ordena según el catálogo."""
    seleccionados = set(lista or [])
    return [clave for clave in TODAS_LAS_CLAVES if clave in seleccionados]
