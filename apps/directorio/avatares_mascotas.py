"""
Fotos de perfil automáticas por especie para cada mascota.

- Perros: 20 avatares distintos (perro_01 .. perro_20) con diferentes razas,
  orejas, patrones de pelaje y accesorios.
- Gatos: 20 avatares distintos (gato_01 .. gato_20) con diferentes mantos,
  ojos, orejas y accesorios.
- Otras especies (ave, conejo, roedor, otro): avatar propio de su especie.

Cada avatar se genera como SVG vectorial limpio y se cachea en memoria como
Data URI (data:image/svg+xml;base64,...) para usarlo en cualquier <img> o JSON
sin archivos pesados ni peticiones extra.
"""

import base64
import random
from dataclasses import dataclass
from functools import lru_cache


@dataclass(frozen=True)
class EstiloAvatar:
    clave: str
    especie: str
    nombre: str
    fondo_a: str
    fondo_b: str
    pelaje: str
    secundario: str
    hocico: str
    orejas: str
    ojos: str = "#1F1530"
    nariz: str = "#1F1530"
    estilo_orejas: str = "caidas"
    patron: str = "liso"
    accesorio: str = "ninguno"
    color_accesorio: str = "#EC4899"


AVATARES_PERRO = (
    EstiloAvatar("perro_01", "perro", "Golden Retriever", "#FEF3C7", "#F59E0B", "#EAB308", "#CA8A04", "#FEF9C3", "#B45309", estilo_orejas="largas", patron="liso", accesorio="collar", color_accesorio="#EF4444"),
    EstiloAvatar("perro_02", "perro", "Husky Siberiano", "#E0F2FE", "#0284C7", "#64748B", "#F8FAFC", "#FFFFFF", "#334155", ojos="#0EA5E9", estilo_orejas="erguidas", patron="mascara", accesorio="panuelo", color_accesorio="#0284C7"),
    EstiloAvatar("perro_03", "perro", "Pug", "#FFEDD5", "#EA580C", "#E7CBA9", "#44403C", "#292524", "#292524", estilo_orejas="dobladas", patron="mascara_oscura", accesorio="collar", color_accesorio="#8B5CF6"),
    EstiloAvatar("perro_04", "perro", "Bulldog Francés", "#EDE9FE", "#7C3AED", "#F5E6D3", "#3F3F46", "#E7D5C0", "#27272A", estilo_orejas="murcielago", patron="parche", accesorio="panuelo", color_accesorio="#EC4899"),
    EstiloAvatar("perro_05", "perro", "Poodle Blanco", "#FCE7F3", "#DB2777", "#FFFFFF", "#F1F5F9", "#F8FAFC", "#E2E8F0", estilo_orejas="largas", patron="rizado", accesorio="lazo", color_accesorio="#EC4899"),
    EstiloAvatar("perro_06", "perro", "Beagle", "#DCFCE7", "#16A34A", "#FFFFFF", "#B45309", "#FFFFFF", "#78350F", estilo_orejas="largas", patron="tricolor", accesorio="collar", color_accesorio="#16A34A"),
    EstiloAvatar("perro_07", "perro", "Dálmata", "#F1F5F9", "#475569", "#FFFFFF", "#1E293B", "#F8FAFC", "#1E293B", estilo_orejas="caidas", patron="manchas", accesorio="collar", color_accesorio="#DC2626"),
    EstiloAvatar("perro_08", "perro", "Chihuahua", "#FEF9C3", "#CA8A04", "#F4C284", "#D97706", "#FEF3C7", "#B45309", estilo_orejas="murcielago", patron="cejas", accesorio="collar", color_accesorio="#F43F5E"),
    EstiloAvatar("perro_09", "perro", "Pastor Alemán", "#FEE2E2", "#B91C1C", "#C27D38", "#1C1917", "#292524", "#1C1917", estilo_orejas="erguidas", patron="mascara_oscura", accesorio="panuelo", color_accesorio="#DC2626"),
    EstiloAvatar("perro_10", "perro", "Pomerania", "#FFE4E6", "#E11D48", "#FB923C", "#FED7AA", "#FFF7ED", "#EA580C", estilo_orejas="erguidas", patron="rizado", accesorio="lazo", color_accesorio="#F43F5E"),
    EstiloAvatar("perro_11", "perro", "Salchicha", "#FEF3C7", "#B45309", "#7C2D12", "#D97706", "#C2410C", "#431407", estilo_orejas="largas", patron="cejas", accesorio="collar", color_accesorio="#10B981"),
    EstiloAvatar("perro_12", "perro", "Border Collie", "#DBEAFE", "#2563EB", "#1E293B", "#FFFFFF", "#FFFFFF", "#0F172A", estilo_orejas="dobladas", patron="bicolor", accesorio="panuelo", color_accesorio="#2563EB"),
    EstiloAvatar("perro_13", "perro", "Corgi", "#FFEDD5", "#F97316", "#F59E0B", "#FFFFFF", "#FFFFFF", "#D97706", estilo_orejas="murcielago", patron="bicolor", accesorio="collar", color_accesorio="#0EA5E9"),
    EstiloAvatar("perro_14", "perro", "Boxer", "#E0E7FF", "#4F46E5", "#B45309", "#FFFFFF", "#F8FAFC", "#78350F", estilo_orejas="dobladas", patron="mascara", accesorio="collar", color_accesorio="#6366F1"),
    EstiloAvatar("perro_15", "perro", "Cocker Spaniel", "#FCE7F3", "#BE185D", "#D97706", "#FDE68A", "#FEF3C7", "#92400E", estilo_orejas="largas", patron="liso", accesorio="lazo", color_accesorio="#A855F7"),
    EstiloAvatar("perro_16", "perro", "Schnauzer", "#E2E8F0", "#334155", "#64748B", "#E2E8F0", "#F8FAFC", "#475569", estilo_orejas="dobladas", patron="bigote", accesorio="panuelo", color_accesorio="#0D9488"),
    EstiloAvatar("perro_17", "perro", "Pitbull Azul", "#CFFAFE", "#0891B2", "#64748B", "#CBD5E1", "#F1F5F9", "#475569", estilo_orejas="dobladas", patron="parche", accesorio="collar", color_accesorio="#06B6D4"),
    EstiloAvatar("perro_18", "perro", "Samoyedo", "#E0F2FE", "#38BDF8", "#FFFFFF", "#E0F2FE", "#FFFFFF", "#E2E8F0", estilo_orejas="erguidas", patron="rizado", accesorio="panuelo", color_accesorio="#38BDF8"),
    EstiloAvatar("perro_19", "perro", "Yorkshire Terrier", "#F3E8FF", "#9333EA", "#B45309", "#475569", "#FDE68A", "#334155", estilo_orejas="erguidas", patron="bigote", accesorio="lazo", color_accesorio="#EC4899"),
    EstiloAvatar("perro_20", "perro", "Labrador Chocolate", "#D1FAE5", "#059669", "#78350F", "#92400E", "#A16207", "#451A03", estilo_orejas="caidas", patron="liso", accesorio="collar", color_accesorio="#10B981"),
)

AVATARES_GATO = (
    EstiloAvatar("gato_01", "gato", "Atigrado Naranja", "#FFEDD5", "#F97316", "#FB923C", "#C2410C", "#FED7AA", "#EA580C", ojos="#15803D", nariz="#EC4899", patron="rayas", accesorio="collar", color_accesorio="#0EA5E9"),
    EstiloAvatar("gato_02", "gato", "Siamés", "#E0F2FE", "#0284C7", "#FEF3C7", "#44403C", "#57534E", "#292524", ojos="#0284C7", nariz="#292524", patron="siames", accesorio="collar", color_accesorio="#2563EB"),
    EstiloAvatar("gato_03", "gato", "Negro Místico", "#EDE9FE", "#6D28D9", "#1F2937", "#111827", "#374151", "#111827", ojos="#FACC15", nariz="#F472B6", patron="liso", accesorio="collar", color_accesorio="#F59E0B"),
    EstiloAvatar("gato_04", "gato", "Blanco Nieve", "#FCE7F3", "#EC4899", "#FFFFFF", "#E2E8F0", "#F8FAFC", "#F1F5F9", ojos="#38BDF8", nariz="#F472B6", patron="liso", accesorio="lazo", color_accesorio="#EC4899"),
    EstiloAvatar("gato_05", "gato", "Calicó", "#FEF3C7", "#D97706", "#FFFFFF", "#EA580C", "#FFFFFF", "#1F2937", ojos="#16A34A", nariz="#F472B6", patron="calico", accesorio="collar", color_accesorio="#10B981"),
    EstiloAvatar("gato_06", "gato", "Azul Británico", "#E2E8F0", "#475569", "#64748B", "#475569", "#94A3B8", "#475569", ojos="#F59E0B", nariz="#334155", patron="liso", accesorio="panuelo", color_accesorio="#7C3AED"),
    EstiloAvatar("gato_07", "gato", "Esmoquin", "#DBEAFE", "#1D4ED8", "#1E293B", "#FFFFFF", "#FFFFFF", "#0F172A", ojos="#22C55E", nariz="#F472B6", patron="esmoquin", accesorio="lazo", color_accesorio="#EF4444"),
    EstiloAvatar("gato_08", "gato", "Persa Crema", "#FEF9C3", "#EAB308", "#FDE68A", "#F59E0B", "#FEF3C7", "#D97706", ojos="#0D9488", nariz="#FB7185", patron="esponjoso", accesorio="lazo", color_accesorio="#A855F7"),
    EstiloAvatar("gato_09", "gato", "Bengalí", "#DCFCE7", "#15803D", "#D97706", "#451A03", "#FEF3C7", "#92400E", ojos="#16A34A", nariz="#B45309", patron="manchas", accesorio="collar", color_accesorio="#16A34A"),
    EstiloAvatar("gato_10", "gato", "Carey", "#FEE2E2", "#DC2626", "#292524", "#EA580C", "#D97706", "#1C1917", ojos="#F59E0B", nariz="#FB7185", patron="moteado", accesorio="collar", color_accesorio="#F97316"),
    EstiloAvatar("gato_11", "gato", "Sphynx", "#FFE4E6", "#E11D48", "#FBCFE8", "#F9A8D4", "#FCE7F3", "#F472B6", ojos="#0EA5E9", nariz="#EC4899", estilo_orejas="grandes", patron="liso", accesorio="collar", color_accesorio="#8B5CF6"),
    EstiloAvatar("gato_12", "gato", "Scottish Fold", "#F1F5F9", "#64748B", "#94A3B8", "#64748B", "#E2E8F0", "#64748B", ojos="#D97706", nariz="#F472B6", estilo_orejas="dobladas", patron="rayas", accesorio="panuelo", color_accesorio="#EC4899"),
    EstiloAvatar("gato_13", "gato", "Ragdoll", "#E0E7FF", "#4F46E5", "#F8FAFC", "#64748B", "#FFFFFF", "#475569", ojos="#2563EB", nariz="#F472B6", patron="siames", accesorio="lazo", color_accesorio="#3B82F6"),
    EstiloAvatar("gato_14", "gato", "Canela", "#FFEDD5", "#C2410C", "#C2410C", "#7C2D12", "#FDBA74", "#9A3412", ojos="#EAB308", nariz="#7C2D12", patron="rayas", accesorio="collar", color_accesorio="#F59E0B"),
    EstiloAvatar("gato_15", "gato", "Vaquita", "#D1FAE5", "#059669", "#FFFFFF", "#1F2937", "#FFFFFF", "#1F2937", ojos="#10B981", nariz="#F472B6", patron="manchas", accesorio="panuelo", color_accesorio="#10B981"),
    EstiloAvatar("gato_16", "gato", "Atigrado Plata", "#CFFAFE", "#0891B2", "#CBD5E1", "#475569", "#F8FAFC", "#64748B", ojos="#06B6D4", nariz="#EC4899", patron="rayas", accesorio="collar", color_accesorio="#0891B2"),
    EstiloAvatar("gato_17", "gato", "Maine Coon", "#FEF3C7", "#92400E", "#A16207", "#451A03", "#FEF3C7", "#713F12", ojos="#16A34A", nariz="#B45309", patron="esponjoso", accesorio="panuelo", color_accesorio="#B45309"),
    EstiloAvatar("gato_18", "gato", "Crema Pastel", "#F3E8FF", "#9333EA", "#FEF08A", "#FACC15", "#FEFCE8", "#EAB308", ojos="#8B5CF6", nariz="#F472B6", patron="liso", accesorio="collar", color_accesorio="#A855F7"),
    EstiloAvatar("gato_19", "gato", "Lavanda", "#EDE9FE", "#7C3AED", "#C4B5FD", "#8B5CF6", "#EDE9FE", "#7C3AED", ojos="#10B981", nariz="#EC4899", patron="bicolor", accesorio="lazo", color_accesorio="#7C3AED"),
    EstiloAvatar("gato_20", "gato", "Caramelo", "#FED7AA", "#EA580C", "#D97706", "#78350F", "#FEF3C7", "#92400E", ojos="#0EA5E9", nariz="#FB7185", patron="bicolor", accesorio="collar", color_accesorio="#F43F5E"),
)

CLAVES_PERRO = tuple(a.clave for a in AVATARES_PERRO)
CLAVES_GATO = tuple(a.clave for a in AVATARES_GATO)
AVATAR_ESTILO_POR_CLAVE = {a.clave: a for a in AVATARES_PERRO + AVATARES_GATO}

OTRAS_ESPECIES = ("ave", "conejo", "roedor", "otro")


def elegir_avatar_mascota(especie):
    """Elige automáticamente un avatar acorde a la especie."""
    esp = (especie or "otro").strip().lower()
    if esp == "perro":
        return random.choice(CLAVES_PERRO)
    if esp == "gato":
        return random.choice(CLAVES_GATO)
    return esp if esp in OTRAS_ESPECIES else "otro"


def avatar_por_indice(especie, numero):
    """Asigna de forma determinista y repartida (útil en migraciones de datos)."""
    esp = (especie or "otro").strip().lower()
    idx = abs(int(numero or 0))
    if esp == "perro":
        return CLAVES_PERRO[idx % len(CLAVES_PERRO)]
    if esp == "gato":
        return CLAVES_GATO[idx % len(CLAVES_GATO)]
    return esp if esp in OTRAS_ESPECIES else "otro"


def avatar_corresponde_a_especie(clave, especie):
    esp = (especie or "otro").strip().lower()
    if esp == "perro":
        return clave in CLAVES_PERRO
    if esp == "gato":
        return clave in CLAVES_GATO
    esperado = esp if esp in OTRAS_ESPECIES else "otro"
    return clave == esperado


def _svg_perro(e: EstiloAvatar) -> str:
    # Orejas según estilo
    if e.estilo_orejas == "erguidas":
        orejas = (
            f'<path d="M16 32 L13 11 L28 22 Z" fill="{e.orejas}"/>'
            f'<path d="M48 32 L51 11 L36 22 Z" fill="{e.orejas}"/>'
            f'<path d="M17 28 L16 16 L25 23 Z" fill="#FDA4AF" opacity=".65"/>'
            f'<path d="M47 28 L48 16 L39 23 Z" fill="#FDA4AF" opacity=".65"/>'
        )
    elif e.estilo_orejas == "murcielago":
        orejas = (
            f'<ellipse cx="16" cy="21" rx="7.5" ry="12" transform="rotate(-18 16 21)" fill="{e.orejas}"/>'
            f'<ellipse cx="48" cy="21" rx="7.5" ry="12" transform="rotate(18 48 21)" fill="{e.orejas}"/>'
            f'<ellipse cx="16.5" cy="21.5" rx="4" ry="7.5" transform="rotate(-18 16.5 21.5)" fill="#FDA4AF" opacity=".7"/>'
            f'<ellipse cx="47.5" cy="21.5" rx="4" ry="7.5" transform="rotate(18 47.5 21.5)" fill="#FDA4AF" opacity=".7"/>'
        )
    elif e.estilo_orejas == "largas":
        orejas = (
            f'<ellipse cx="13.5" cy="39" rx="7.5" ry="15" transform="rotate(12 13.5 39)" fill="{e.orejas}"/>'
            f'<ellipse cx="50.5" cy="39" rx="7.5" ry="15" transform="rotate(-12 50.5 39)" fill="{e.orejas}"/>'
        )
    elif e.estilo_orejas == "dobladas":
        orejas = (
            f'<path d="M16 25 Q9 22 10 35 Q14 39 20 31 Z" fill="{e.orejas}"/>'
            f'<path d="M48 25 Q55 22 54 35 Q50 39 44 31 Z" fill="{e.orejas}"/>'
        )
    else:  # caidas
        orejas = (
            f'<ellipse cx="14.5" cy="36" rx="6.8" ry="12.5" transform="rotate(15 14.5 36)" fill="{e.orejas}"/>'
            f'<ellipse cx="49.5" cy="36" rx="6.8" ry="12.5" transform="rotate(-15 49.5 36)" fill="{e.orejas}"/>'
        )

    # Silueta cabeza (rizado tiene nubes esponjosas)
    if e.patron == "rizado":
        cabeza = (
            f'<circle cx="23" cy="22" r="9" fill="{e.pelaje}"/>'
            f'<circle cx="32" cy="19" r="10" fill="{e.pelaje}"/>'
            f'<circle cx="41" cy="22" r="9" fill="{e.pelaje}"/>'
            f'<ellipse cx="32" cy="37" rx="18" ry="16" fill="{e.pelaje}"/>'
        )
    else:
        cabeza = f'<ellipse cx="32" cy="36" rx="18.5" ry="17" fill="{e.pelaje}"/>'

    # Patrón facial
    patron = ""
    if e.patron == "mascara":
        patron = (
            f'<path d="M18 33 Q24 22 32 28 Q40 22 46 33 Q47 47 32 51 Q17 47 18 33 Z" fill="{e.secundario}"/>'
        )
    elif e.patron == "mascara_oscura":
        patron = f'<ellipse cx="32" cy="41" rx="11.5" ry="8.8" fill="{e.secundario}" opacity=".85"/>'
    elif e.patron == "manchas":
        patron = (
            f'<circle cx="22" cy="27" r="3.4" fill="{e.secundario}"/>'
            f'<circle cx="42" cy="29" r="2.8" fill="{e.secundario}"/>'
            f'<circle cx="37" cy="22" r="2.1" fill="{e.secundario}"/>'
            f'<circle cx="19" cy="41" r="2.4" fill="{e.secundario}"/>'
        )
    elif e.patron == "parche":
        patron = f'<ellipse cx="24" cy="33" rx="6.5" ry="5.8" fill="{e.secundario}" opacity=".85"/>'
    elif e.patron == "tricolor":
        patron = (
            f'<path d="M14 34 Q18 19 30 22 L28 34 Z" fill="{e.secundario}"/>'
            f'<path d="M50 34 Q46 19 34 22 L36 34 Z" fill="#1F2937"/>'
        )
    elif e.patron == "bicolor":
        patron = f'<path d="M28 19 Q32 18 36 19 L34 38 L30 38 Z" fill="{e.secundario}"/>'
    elif e.patron == "cejas":
        patron = (
            f'<ellipse cx="24" cy="27" rx="3.2" ry="1.6" fill="{e.secundario}"/>'
            f'<ellipse cx="40" cy="27" rx="3.2" ry="1.6" fill="{e.secundario}"/>'
        )
    elif e.patron == "bigote":
        patron = (
            f'<ellipse cx="26" cy="42.5" rx="6.5" ry="3.6" fill="{e.secundario}"/>'
            f'<ellipse cx="38" cy="42.5" rx="6.5" ry="3.6" fill="{e.secundario}"/>'
        )

    # Hocico
    hocico = f'<ellipse cx="32" cy="42" rx="10.5" ry="8" fill="{e.hocico}"/>' if e.patron != "mascara_oscura" else ""

    # Accesorios
    accesorio = ""
    if e.accesorio == "collar":
        accesorio = (
            f'<path d="M18 52 Q32 58 46 52" stroke="{e.color_accesorio}" stroke-width="5" stroke-linecap="round"/>'
            f'<circle cx="32" cy="56" r="3.2" fill="#FACC15" stroke="#B45309" stroke-width="1"/>'
        )
    elif e.accesorio == "panuelo":
        accesorio = f'<path d="M19 51 Q32 55 45 51 L32 62 Z" fill="{e.color_accesorio}"/>'
    elif e.accesorio == "lazo":
        accesorio = (
            f'<path d="M32 17 L24 12 L25 20 Z M32 17 L40 12 L39 20 Z" fill="{e.color_accesorio}"/>'
            f'<circle cx="32" cy="17" r="2.6" fill="#fff" stroke="{e.color_accesorio}" stroke-width="1.5"/>'
        )

    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64" fill="none">'
        f'<defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1">'
        f'<stop offset="0%" stop-color="{e.fondo_a}"/><stop offset="100%" stop-color="{e.fondo_b}"/>'
        f'</linearGradient></defs>'
        f'<circle cx="32" cy="32" r="32" fill="url(#g)"/>'
        f'{orejas}{cabeza}{patron}{hocico}'
        f'<circle cx="24" cy="33" r="3.1" fill="{e.ojos}"/><circle cx="25" cy="32" r="1.1" fill="#fff"/>'
        f'<circle cx="40" cy="33" r="3.1" fill="{e.ojos}"/><circle cx="41" cy="32" r="1.1" fill="#fff"/>'
        f'<ellipse cx="32" cy="39" rx="4.2" ry="2.9" fill="{e.nariz}"/>'
        f'<ellipse cx="31" cy="38.2" rx="1.2" ry=".7" fill="#fff" opacity=".6"/>'
        f'<path d="M29.8 44.5 Q32 49.5 34.2 44.5 Z" fill="#FB7185"/>'
        f'<path d="M32 42 Q29 45.2 26.5 43.8 M32 42 Q35 45.2 37.5 43.8" stroke="#1F1530" stroke-width="1.8" stroke-linecap="round"/>'
        f'{accesorio}</svg>'
    )


def _svg_gato(e: EstiloAvatar) -> str:
    if e.estilo_orejas == "dobladas":
        orejas = (
            f'<path d="M16 29 Q13 17 25 22 L19 31 Z" fill="{e.orejas}"/>'
            f'<path d="M48 29 Q51 17 39 22 L45 31 Z" fill="{e.orejas}"/>'
        )
    elif e.estilo_orejas == "grandes":
        orejas = (
            f'<path d="M16 32 L7 10 L27 21 Z" fill="{e.orejas}"/>'
            f'<path d="M16.5 28 L11 14 L24 22 Z" fill="#FDA4AF" opacity=".75"/>'
            f'<path d="M48 32 L57 10 L37 21 Z" fill="{e.orejas}"/>'
            f'<path d="M47.5 28 L53 14 L40 22 Z" fill="#FDA4AF" opacity=".75"/>'
        )
    else:
        orejas = (
            f'<path d="M16 31 L12 12 L27 22 Z" fill="{e.orejas}"/>'
            f'<path d="M17 28 L15 16 L24 23 Z" fill="#FDA4AF" opacity=".75"/>'
            f'<path d="M48 31 L52 12 L37 22 Z" fill="{e.orejas}"/>'
            f'<path d="M47 28 L49 16 L40 23 Z" fill="#FDA4AF" opacity=".75"/>'
        )

    cabeza = (
        f'<ellipse cx="32" cy="37" rx="20" ry="17.5" fill="{e.pelaje}"/>'
        if e.patron == "esponjoso"
        else f'<ellipse cx="32" cy="37" rx="18.5" ry="16.5" fill="{e.pelaje}"/>'
    )

    patron = ""
    if e.patron == "rayas":
        patron = (
            f'<path d="M29 21 L32 26 L35 21 M25 23 L27 27 M39 23 L37 27" stroke="{e.secundario}" stroke-width="2.1" stroke-linecap="round"/>'
            f'<path d="M14 33 L19 34 M14 38 L19 38 M50 33 L45 34 M50 38 L45 38" stroke="{e.secundario}" stroke-width="1.8" stroke-linecap="round"/>'
        )
    elif e.patron == "siames":
        patron = f'<ellipse cx="32" cy="39" rx="11" ry="8.2" fill="{e.secundario}" opacity=".8"/>'
    elif e.patron == "calico":
        patron = (
            f'<path d="M15 32 Q19 20 30 22 L27 34 Z" fill="{e.secundario}"/>'
            f'<path d="M49 32 Q45 20 36 22 L38 33 Z" fill="#1F2937"/>'
        )
    elif e.patron == "esmoquin":
        patron = f'<path d="M21 43 Q32 34 43 43 Q40 53 32 53 Q24 53 21 43 Z" fill="{e.secundario}"/>'
    elif e.patron == "manchas":
        patron = (
            f'<circle cx="21" cy="27" r="3.4" fill="{e.secundario}"/>'
            f'<circle cx="42" cy="28" r="3" fill="{e.secundario}"/>'
            f'<circle cx="33" cy="23" r="2.2" fill="{e.secundario}"/>'
        )
    elif e.patron == "moteado":
        patron = (
            f'<ellipse cx="22" cy="30" rx="5" ry="4" fill="{e.secundario}" opacity=".85"/>'
            f'<ellipse cx="42" cy="40" rx="4.5" ry="3.5" fill="#FACC15" opacity=".75"/>'
        )
    elif e.patron == "bicolor":
        patron = f'<path d="M22 44 Q32 36 42 44 Q38 53 32 53 Q26 53 22 44 Z" fill="{e.hocico}"/>'

    accesorio = ""
    if e.accesorio == "collar":
        accesorio = (
            f'<path d="M19 52 Q32 57 45 52" stroke="{e.color_accesorio}" stroke-width="4.5" stroke-linecap="round"/>'
            f'<circle cx="32" cy="56" r="3" fill="#FACC15"/>'
        )
    elif e.accesorio == "panuelo":
        accesorio = f'<path d="M20 51 Q32 55 44 51 L32 61 Z" fill="{e.color_accesorio}"/>'
    elif e.accesorio == "lazo":
        accesorio = (
            f'<path d="M24 21 L18 16 L20 24 Z M24 21 L30 18 L27 25 Z" fill="{e.color_accesorio}"/>'
            f'<circle cx="24" cy="21" r="2.2" fill="#fff"/>'
        )

    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64" fill="none">'
        f'<defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1">'
        f'<stop offset="0%" stop-color="{e.fondo_a}"/><stop offset="100%" stop-color="{e.fondo_b}"/>'
        f'</linearGradient></defs>'
        f'<circle cx="32" cy="32" r="32" fill="url(#g)"/>'
        f'{orejas}{cabeza}{patron}'
        f'<ellipse cx="24.5" cy="35" rx="3.4" ry="3.6" fill="{e.ojos}"/>'
        f'<ellipse cx="24.5" cy="35" rx="1.4" ry="2.8" fill="#111827"/>'
        f'<circle cx="25.6" cy="33.6" r="1.1" fill="#fff"/>'
        f'<ellipse cx="39.5" cy="35" rx="3.4" ry="3.6" fill="{e.ojos}"/>'
        f'<ellipse cx="39.5" cy="35" rx="1.4" ry="2.8" fill="#111827"/>'
        f'<circle cx="40.6" cy="33.6" r="1.1" fill="#fff"/>'
        f'<ellipse cx="20" cy="40.5" rx="3" ry="1.6" fill="#FDA4AF" opacity=".7"/>'
        f'<ellipse cx="44" cy="40.5" rx="3" ry="1.6" fill="#FDA4AF" opacity=".7"/>'
        f'<path d="M29.6 39.5 L34.4 39.5 L32 42.2 Z" fill="{e.nariz}"/>'
        f'<path d="M32 42.2 Q29.6 45 27.3 43.8 M32 42.2 Q34.4 45 36.7 43.8" stroke="#1F1530" stroke-width="1.7" stroke-linecap="round"/>'
        f'<g stroke="#334155" stroke-width="1.3" stroke-linecap="round" opacity=".75">'
        f'<line x1="9" y1="37" x2="18" y2="38.5"/><line x1="9" y1="42" x2="18" y2="41.5"/>'
        f'<line x1="55" y1="37" x2="46" y2="38.5"/><line x1="55" y1="42" x2="46" y2="41.5"/></g>'
        f'{accesorio}</svg>'
    )


def _svg_otra_especie(especie: str) -> str:
    if especie == "ave":
        return (
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64" fill="none">'
            '<circle cx="32" cy="32" r="32" fill="#BAE6FD"/>'
            '<path d="M28 15 Q32 6 37 12 Q40 8 42 16" fill="#FACC15"/>'
            '<ellipse cx="32" cy="39" rx="17" ry="18" fill="#22C55E"/>'
            '<ellipse cx="32" cy="45" rx="11" ry="11" fill="#DCFCE7"/>'
            '<circle cx="24" cy="32" r="5" fill="#fff"/><circle cx="25" cy="32" r="2.6" fill="#1F1530"/>'
            '<circle cx="40" cy="32" r="5" fill="#fff"/><circle cx="39" cy="32" r="2.6" fill="#1F1530"/>'
            '<path d="M28 37 Q32 34 36 37 Q32 45 28 37 Z" fill="#F59E0B"/></svg>'
        )
    if especie == "conejo":
        return (
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64" fill="none">'
            '<circle cx="32" cy="32" r="32" fill="#DDD6FE"/>'
            '<ellipse cx="23" cy="18" rx="5.5" ry="13" transform="rotate(-10 23 18)" fill="#fff"/>'
            '<ellipse cx="23" cy="19" rx="2.8" ry="8" transform="rotate(-10 23 19)" fill="#F9A8D4"/>'
            '<ellipse cx="41" cy="18" rx="5.5" ry="13" transform="rotate(10 41 18)" fill="#fff"/>'
            '<ellipse cx="41" cy="19" rx="2.8" ry="8" transform="rotate(10 41 19)" fill="#F9A8D4"/>'
            '<ellipse cx="32" cy="40" rx="18" ry="15.5" fill="#fff"/>'
            '<circle cx="25" cy="38" r="3" fill="#1F1530"/><circle cx="39" cy="38" r="3" fill="#1F1530"/>'
            '<ellipse cx="32" cy="42.5" rx="2.6" ry="1.8" fill="#F472B6"/></svg>'
        )
    if especie == "roedor":
        return (
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64" fill="none">'
            '<circle cx="32" cy="32" r="32" fill="#FED7AA"/>'
            '<circle cx="17" cy="22" r="7" fill="#D97706"/><circle cx="17" cy="22" r="4" fill="#FDBA74"/>'
            '<circle cx="47" cy="22" r="7" fill="#D97706"/><circle cx="47" cy="22" r="4" fill="#FDBA74"/>'
            '<ellipse cx="32" cy="38" rx="19" ry="17" fill="#F59E0B"/>'
            '<ellipse cx="32" cy="43" rx="13" ry="11" fill="#FEF3C7"/>'
            '<circle cx="24" cy="35" r="3" fill="#1F1530"/><circle cx="40" cy="35" r="3" fill="#1F1530"/>'
            '<ellipse cx="32" cy="40" rx="2.4" ry="1.7" fill="#EC4899"/></svg>'
        )
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64" fill="none">'
        '<circle cx="32" cy="32" r="32" fill="#E9D5FF"/>'
        '<circle cx="22" cy="24" r="5" fill="#7C3AED"/><circle cx="32" cy="19" r="5" fill="#7C3AED"/>'
        '<circle cx="42" cy="24" r="5" fill="#7C3AED"/><circle cx="47" cy="33" r="4.5" fill="#7C3AED"/>'
        '<path d="M22 44 C20 35 26 29 32 29 C38 29 44 35 42 44 C40 49 35 47 32 47 C29 47 24 49 22 44 Z" fill="#9333EA"/></svg>'
    )


@lru_cache(maxsize=64)
def avatar_svg(clave, especie="otro"):
    estilo = AVATAR_ESTILO_POR_CLAVE.get(clave)
    if estilo:
        return _svg_perro(estilo) if estilo.especie == "perro" else _svg_gato(estilo)
    return _svg_otra_especie((especie or "otro").strip().lower())


@lru_cache(maxsize=64)
def avatar_data_uri(clave, especie="otro"):
    svg = avatar_svg(clave, especie).encode("utf-8")
    return "data:image/svg+xml;base64," + base64.b64encode(svg).decode("ascii")
