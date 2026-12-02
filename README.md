<div align="center">

# 🐾 Prados Pets

### Sistema de gestión para clínica veterinaria

Directorio · Agenda · Historia clínica · Récipe · Hospitalización · Peluquería · Inventario · Facturación y caja · Reportes

![Django](https://img.shields.io/badge/Django-6.1-092E20?logo=django&logoColor=white)
![Python](https://img.shields.io/badge/Python-3.12%2B-3776AB?logo=python&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-Supabase-336791?logo=postgresql&logoColor=white)
![Railway](https://img.shields.io/badge/Deploy-Railway-0B0D0E?logo=railway&logoColor=white)
![Metodología](https://img.shields.io/badge/Metodolog%C3%ADa-Scrum-7c3aed)
![Entregable](https://img.shields.io/badge/Entregable-E1-f472b6)
![Sprint](https://img.shields.io/badge/Sprint-6%20de%206-0ea5e9)
![Pruebas](https://img.shields.io/badge/Pruebas-410-22c55e)

</div>

---

## 📋 Contenido

- [Acerca del proyecto](#-acerca-del-proyecto)
- [Estado actual](#-estado-actual)
- [Módulos y funcionalidades](#-módulos-y-funcionalidades)
- [Stack tecnológico](#️-stack-tecnológico)
- [Estructura del repositorio](#️-estructura-del-repositorio)
- [Cómo levantar el proyecto en local](#-cómo-levantar-el-proyecto-en-local)
- [Pruebas automatizadas](#-pruebas-automatizadas)
- [Cuentas de prueba](#-cuentas-de-prueba-solo-desarrollo)
- [Carga masiva de inventario](#-carga-masiva-de-inventario)
- [Despliegue, copias y entrega](#️-despliegue-copias-y-entrega)
- [Flujo de trabajo con Git](#-flujo-de-trabajo-con-git)
- [Product Backlog actualizado](#-product-backlog-actualizado)
- [Defectos y deuda técnica](#-defectos-y-deuda-técnica)
- [Equipo](#-equipo)
- [Cliente](#-cliente)

---

## 🩺 Acerca del proyecto

**AppWeb Prados Pets** es el sistema de gestión de la clínica veterinaria **Prados Pets** (Cúcuta). Reúne en una sola aplicación web el directorio de clientes y mascotas con clasificación por recurrencia, la agenda unificada de consulta y peluquería, la historia clínica con récipe médico, la hospitalización, el inventario con descuento automático y alertas, la facturación consolidada con control de caja y los reportes operativos y financieros.

Proyecto de la asignatura *Administración de Proyectos Informáticos*, entregable **E1**. Se trabajó con **Scrum**: **6 sprints de dos semanas** en **2 iteraciones**, del **14/09/2026 al 03/12/2026**.

---

## 📈 Estado actual

> Corte: **2 de diciembre de 2026**. **Sprint 6** (23/11 – 03/12) completado: alcance funcional de E1 terminado al 100 %.

| Indicador | Valor |
|---|---|
| Ítems del backlog | 21 (PB-01 a PB-21) |
| ✅ Terminados | **21 de 21 (100 %)** |
| 🟡 Parciales / ⏳ Sin iniciar | 0 |
| Horas del backlog terminadas | **1.134 h de 1.134 h (100 %)** |
| Pruebas automatizadas | **410 pruebas** (verificadas en CI con PostgreSQL 16) |
| Chequeos de Django | `check` sin errores y `makemigrations --check` sin migraciones pendientes |

```
Sprint 1  ██████████  Cerrado    RF16, RF17              Acceso y usuarios
Sprint 2  ██████████  Cerrado    RF04                    Directorio
Sprint 3  ██████████  Cerrado    RF05                    Agenda, citas y cancelación con motivo
Sprint 4  ██████████  Cerrado    RF06, RF09, RF12        Historia clínica, carga masiva, recordatorios
Sprint 5  ██████████  Cerrado    RF07, RF08, RF10, RF15  Récipe, peluquería, stock y recurrencia
Sprint 6  ██████████  Cerrado    RF13, RF14, RF11        Facturación y caja, reportes y alertas
```

### Cambios desde el corte anterior (19/11)

- **PB-11 (cancelación de peluquería):** ya se puede cancelar una cita de peluquería con motivo obligatorio tanto desde el calendario como desde Facturación, liberando el horario y devolviendo los insumos al inventario (`apps/peluqueria/cancelacion.py`).
- **PB-18 (clientes recurrentes por colores):** clasificación automática según las visitas de los últimos 12 meses (`Nuevo` gris, `Ocasional` azul, `Frecuente` verde y `VIP` dorado), con señales, comando `recalcular_visitas` e insignias en búsqueda, directorio, ficha del dueño y facturación.
- **PB-19 (factura consolidada y caja):** armado de borradores y cobro consolidado de consultas, peluquería y productos (impidiendo doble facturación desde la base de datos), consecutivo automático, PDF de factura, anulación con motivo y control de caja con ingresos y gastos (arriendo, servicios públicos, nómina, compras, otros).
- **PB-20 (reportes):** módulo completo en `/reportes/` por **día, semana y mes** con desgloses, gráficas, pronóstico, análisis textual, rotación de inventario, vencimientos, comisiones semanales por groomer, balance y exportación a PDF.
- **PB-21 (alertas de inventario):** alertas unificadas entre la campana y los filtros del inventario con los umbrales del acta (`agotado` = 0, `crítico` < 2, `bajo` < 5) y alertas de vencimiento con fecha y número de lote.
- **Rediseño visual y modo día/noche:** nueva interfaz con la identidad de Prados Pets (morado del logo, tipografías Fredoka y Atkinson Hyperlegible Next), panel principal renovado y selector de modo claro/oscuro en todas las pantallas.
- **Integración continua, seguridad, copias y entrega:** workflow de CI con PostgreSQL 16 (`.github/workflows/ci.yml`), cierre de la Data API de Supabase con RLS (`asegurar_bd`), copias de seguridad semanales cifradas (`infra/backups/`) y comando `limpiar_para_entrega` para dejar la base vacía con un administrador al entregar a la clínica.

---

## 🧩 Módulos y funcionalidades

| Módulo | Ruta | Qué hace hoy |
|---|---|---|
| **Usuarios y roles** | `/panel/`, `/usuarios/`, `/roles/` | Inicio y cierre de sesión, panel principal renovado con modo día/noche, alta/edición/baja de usuarios y roles (solo administrador), protección del último administrador y de los roles base. Roles: administrador, veterinario, auxiliar, groomer y domiciliario. |
| **Notificaciones** | `/notificaciones/` | Campana en la barra superior, según el rol: recordatorios de vacunación y baño por avisar (de hoy o atrasados) y alertas de inventario (vencidos, agotados, stock crítico < 2, stock bajo < 5 y por vencer en 30 días, con lote y fecha). Se carga después de la página para no retrasarla. |
| **Directorio** | `/directorio/` | Registro y edición de dueños y mascotas, código de mascota con año y mes (`M{AAMM}-XXXX`), peso y antecedentes de vacunación, clasificación automática por colores de clientes recurrentes (ventana de 12 meses), búsqueda en tiempo real, listados con filtro por nivel y exportación a Excel. |
| **Agenda de consulta** | `/agendamiento/` | Calendario visual por día y semana (consulta y peluquería juntas), agendamiento con validación de cruces por veterinario, cancelación con motivo para consulta y peluquería y comprobante PDF. |
| **Historia clínica** | `/clinico/historial/` | 8 tipos de registro (consulta general, vacunación, desparasitación, sedación, cirugía, eutanasia, control posoperatorio y otro), con constantes vitales, examen por sistemas, adjuntos, edición/anulación con trazabilidad inmutable (`TrazaClinica`) y PDF. Los medicamentos e insumos usados se descuentan del inventario en la misma transacción. |
| **Récipe médico** | `/clinico/registro/<id>/receta/pdf/` | Medicamentos del catálogo con dosis, frecuencia, duración e indicaciones por ítem, asociados al registro clínico, con PDF del récipe (`RX-XXXXXX`). |
| **Hospitalización** | `/clinico/hospitalizacion/` | Ingreso de pacientes, rondas de evolución diaria, alta con condición de salida y epicrisis en PDF. Se origina en la atención médica: no se agenda. |
| **Recordatorios** | `/clinico/recordatorios/` | Próximas vacunas y baños por mascota según el intervalo configurado en la cita. Se marcan como avisados y, mientras no se marquen, siguen apareciendo unos días para que no se pierdan. Mensaje de WhatsApp listo para enviar. |
| **Peluquería** | `/peluqueria/` | Agendamiento con groomer, raza, tamaño, condición del pelaje, tipo de servicio, duración y precio; comisión del 40 % calculada automáticamente; validación de cruces por groomer; descuento de insumos y devolución automática al cancelar con motivo; comprobante PDF interno y PDF de confirmación para el cliente por WhatsApp sin iniciar sesión. |
| **Inventario** | `/inventario/` | Productos, medicamentos y servicios; fecha de vencimiento y número de lote; reposición y salidas manuales con motivo; retiro y reactivación de productos; kardex de movimientos; insumos de peluquería; alertas por stock agotado, crítico (< 2), bajo (< 5) y vencimientos; carga masiva y exportación a Excel. |
| **Facturación y caja** | `/facturacion/`, `/facturacion/facturas/`, `/facturacion/caja/` | **Factura consolidada** (borrador → cobro con consecutivo, medio de pago, descuento automático de stock y PDF; anulación con motivo y reversa), **caja** con registro de ingresos y egresos (arriendo, servicios públicos, nómina, compras, otros) y **panel de ganancias por groomer** (comisión del 40 %, cierre de servicios y exportación a Excel). El groomer solo ve sus comisiones. |
| **Reportes** | `/reportes/` | Exclusivo del administrador. Reportes por **día, semana y mes** con desglose por hora o por día, gráficas interactivas, tendencia y pronóstico, análisis textual automático, rotación de productos, vencimientos, comisiones semanales por groomer, balance de caja y descarga en PDF (con caché). |

---

## 🛠️ Stack tecnológico

| Capa | Tecnología |
|---|---|
| Backend y frontend | Django 6.1 (Python 3.12+, CI en 3.14), arquitectura MVT, plantillas Django + CSS/JS con tema claro/oscuro |
| Base de datos | PostgreSQL en Supabase, con pool de conexiones (`psycopg-pool`) y RLS automático |
| PDF | `xhtml2pdf` |
| Excel | `openpyxl` |
| Mensajería | Enlaces de WhatsApp (`wa.me`) con el mensaje ya redactado |
| Producción | Railway + Gunicorn + WhiteNoise |
| CI y respaldos | GitHub Actions (PostgreSQL 16) + copias semanales `pg_dump` cifradas con GPG (AES-256) |
| Configuración | `python-dotenv` (`.env`) |
| Gestión | GitHub Issues + GitHub Projects, Scrum |

---

## 🗂️ Estructura del repositorio

```
AppWeb-Prados-Pets/
├── .github/workflows/
│   └── ci.yml              # integración continua: check, makemigrations --check y test (PostgreSQL 16)
├── apps/
│   ├── usuarios/           # login, roles, permisos, panel, notificaciones, seguridad_bd, comandos de gestión
│   ├── directorio/         # dueños, mascotas, recurrencia por colores, vacunación, búsqueda, Excel
│   ├── agendamiento/       # citas de consulta, calendario unificado, cancelación, PDF
│   ├── clinico/            # historia clínica, récipe, hospitalización, recordatorios, insumos, PDF
│   ├── peluqueria/         # citas de grooming, comisión 40 %, insumos, cancelación, confirmación al cliente, PDF
│   ├── inventario/         # productos, alertas (PB-21), kardex, servicios de stock, carga masiva Excel
│   ├── facturacion/        # factura consolidada, caja (ingresos/gastos), ganancias por groomer, PDF y Excel
│   └── reportes/           # reportes por día/semana/mes, cálculos, pronóstico, analista, gráficas, PDF
├── config/
│   ├── settings/           # base.py, dev.py, prod.py
│   ├── db.py               # pool de conexiones a Supabase
│   ├── marca.py            # identidad visual y datos de contacto de la clínica para PDFs
│   ├── middleware.py       # exige login en todas las rutas (excepto públicas/firmadas)
│   ├── pdf.py              # utilidades comunes de PDF
│   ├── whatsapp.py         # enlaces wa.me
│   └── urls.py
├── infra/
│   └── backups/            # scripts, workflow y guía de copias semanales cifradas y restauración
├── templates/              # una carpeta por app + base.html + tema claro/oscuro
├── static/                 # css (tema.css y por módulo), js, img (WebP en UI, PNG en PDF), plantilla Excel
├── requirements.txt        # dependencias de producción (las usa Railway)
├── requirements/           # base.txt, dev.txt, prod.txt
├── BACKLOG.md              # Product Backlog oficial del plan del proyecto (PGP)
├── Procfile
├── .env.example
└── manage.py
```

---

## 🚀 Cómo levantar el proyecto en local

### Requisitos

- **Python 3.12 o superior** (Django 6.1 no funciona con versiones anteriores)
- Git
- Acceso a una base PostgreSQL: la compartida en Supabase (credenciales por canal privado con el director del proyecto) o una local

### Pasos

```bash
# 1. Clonar el repositorio
git clone https://github.com/Cruz-Fernando/AppWeb-Prados-Pets.git
cd AppWeb-Prados-Pets

# 2. Crear y activar el entorno virtual
python -m venv venv
source venv/bin/activate          # Windows: venv\Scripts\activate

# 3. Instalar dependencias
pip install -r requirements.txt

# 4. Configurar variables de entorno
cp .env.example .env              # Windows: copy .env.example .env
# Completa DB_NAME, DB_USER, DB_PASSWORD y DB_HOST

# 5. Aplicar migraciones
python manage.py migrate

# 6. (Opcional) Crear las cuentas de prueba
python manage.py crear_usuarios_prueba

# 7. Levantar el servidor
python manage.py runserver
```

Abre `http://127.0.0.1:8000/`.

> 💡 **Base local (opcional):** si no tienes acceso a Supabase, instala PostgreSQL, crea una base vacía (`createdb pradospets`) y pon en `.env`: `DB_NAME=pradospets`, `DB_USER=postgres`, `DB_PASSWORD=<tu clave>`, `DB_HOST=localhost`.

> 💡 **Pool de conexiones:** cada proceso abre como máximo 4 conexiones (variable `DB_POOL_MAX`). El pooler de Supabase limita las conexiones totales y todo el equipo comparte la misma base, así que no conviene subirlo.

---

## 🧪 Pruebas automatizadas

```bash
python manage.py test                 # todo el proyecto (410 pruebas)
python manage.py test apps.reportes   # una sola app
```

Django crea una base de pruebas temporal, así que el usuario de la base necesita permiso para crear bases de datos. Además, el workflow [`.github/workflows/ci.yml`](.github/workflows/ci.yml) corre automáticamente `manage.py check`, `makemigrations --check --dry-run` y `manage.py test` contra un PostgreSQL 16 limpio en cada push y pull request.

Regla del equipo: **no se fusiona a `main` un PR que deje pruebas fallando** o con marcas de conflicto (`<<<<<<<`, `=======`, `>>>>>>>`).

---

## 👤 Cuentas de prueba (solo desarrollo)

> ⚠️ **Nunca usar en producción.** Estas contraseñas son públicas. La migración `0004_seed_usuarios_globales` solo las crea cuando `DEBUG=True`; en producción los usuarios se crean con `createsuperuser`, `limpiar_para_entrega` o desde **Usuarios y Roles**.

| Rol | Usuario | Contraseña |
|---|---|---|
| Administrador | `administrador` | `Admin123*` |
| Veterinario | `veterinario` | `Vet123*` |
| Auxiliar | `auxiliar` | `Auxiliar123*` |
| Groomer | `groomer` | `Groomer123*` |
| Domiciliario | `domiciliario` | `Domicilio123*` |

---

## 📦 Carga masiva de inventario

**Inventario › Carga Masiva Excel** recibe un `.xlsx`. El sistema lee **solo la primera hoja**, con encabezados en la fila 1 y datos desde la fila 2, en este orden:

| Col. | Campo | Obligatorio | Aplica a |
|---|---|---|---|
| A | `Tipo` (`PRODUCTO`, `MEDICAMENTO` o `SERVICIO`) | Sí | Todos |
| B | `Codigo` (único) | Sí | Todos |
| C | `Nombre` | Sí | Todos |
| D | `Descripcion` | No | Todos |
| E | `Precio` (venta, en COP, solo números) | Sí | Todos |
| F | `StockMinimo` (5 si se deja vacío) | No | Producto, medicamento |
| G–J | `PrincipioActivo`, `Concentracion`, `Presentacion`, `RequiereReceta` (SI/NO) | No | Medicamento |
| K–M | `NumeroLote`, `FechaVencimiento` (AAAA-MM-DD), `CantidadLote` | No | Producto, medicamento |

Las filas con error se listan en pantalla y no se guardan; las demás sí. Un código que ya existe se rechaza. La plantilla se descarga desde la misma pantalla.

---

## ☁️ Despliegue, copias y entrega

Producción en **Railway**: `https://appweb-prados-pets.up.railway.app`

El `Procfile` ejecuta en cada despliegue:

```
migrate  →  collectstatic  →  gunicorn (2 workers, timeout 120 s)
```

Al terminar `migrate` se activa RLS en todas las tablas de `public` y se quitan los permisos de los roles `anon` y `authenticated` de Supabase, así la API de datos de Supabase no puede leer ni escribir nada (`apps/usuarios/seguridad_bd.py`).

### Variables de entorno en Railway (ver `.env.example`)

| Variable | Descripción |
|---|---|
| `DJANGO_SETTINGS_MODULE` | `config.settings.prod` |
| `DJANGO_SECRET_KEY` | Clave secreta; sin ella la app no arranca |
| `DJANGO_ALLOWED_HOSTS` | Dominios separados por coma |
| `CSRF_TRUSTED_ORIGINS` | Orígenes con `https://`, separados por coma |
| `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT` | Conexión a Supabase |
| `DB_POOL_MAX` | (Opcional) conexiones máximas por proceso; 4 por defecto |
| `CLINICA_CIUDAD`, `CLINICA_DIRECCION`, `CLINICA_TELEFONO`, `CLINICA_WHATSAPP`, `CLINICA_CORREO`, `CLINICA_INSTAGRAM`, `CLINICA_HORARIO`, `CLINICA_MEDIOS_PAGO` | (Opcional) datos de la clínica impresos en comprobantes y facturas PDF (`config/marca.py`) |

### Copias de seguridad

Las copias semanales de PostgreSQL en Supabase (verificadas mediante restauración de prueba, cifradas con GPG AES-256 y publicadas en releases privados) están documentadas en [`infra/backups/README.md`](infra/backups/README.md).

### Comandos de gestión útiles

| Comando | Para qué sirve |
|---|---|
| `python manage.py crear_usuarios_prueba` | Crea las cuentas de desarrollo (solo local). |
| `python manage.py recalcular_visitas [--simular]` | Recalcula `numero_visitas` y `es_recurrente` de todos los dueños (PB-18) y vincula peluquerías antiguas sin mascota. |
| `python manage.py asegurar_bd [--simular]` | Activa RLS en `public` y revoca permisos de `anon` y `authenticated` en Supabase. |
| `python manage.py limpiar_para_entrega [--confirmar]` | Vacía todas las tablas de datos en una sola transacción, reinicia IDs y deja únicamente el rol `administrador` con un usuario inicial (por defecto `OmarPradosPets`) para entregar la app limpia a la clínica. Sin `--confirmar` solo simula. |

**Antes de hacer push a `main`:** corre `python manage.py check`, `python manage.py makemigrations --check` y `python manage.py test`.

---

## 🌿 Flujo de trabajo con Git

- `main`: rama estable; es la que despliega Railway y valida CI.
- Una rama por ítem o HU, creada desde `main`: `PB-18-colores-clientes`, `fix/cancelar-peluqueria`, etc.
- Se integra a `main` solo por **Pull Request**, con revisión de otra pareja y la descripción `Closes #N`.
- Antes de abrir el PR: `git pull origin main`, resolver conflictos **revisando cada bloque** y correr las pruebas.
- Si dos ramas crean migraciones en la misma app, crea la migración de fusión con `python manage.py makemigrations --merge` y súbela en el mismo PR.

---

## 🗃️ Product Backlog actualizado

> Actualizado al **02/12/2026** según el código de `main`. Las estimaciones, responsables y criterios de aceptación completos están en [`BACKLOG.md`](BACKLOG.md).

**Estado:** ✅ Terminado

### Iteración 1

| ID | Sp. | RF | Elemento | Est. (h) | Estado | Observaciones |
|:--|:--:|:--|:--|:-:|:-:|---|
| PB-01 | 1 | RF16 | Control de acceso por rol (login y logout) | 67 | ✅ | Middleware global de login y permisos por `id_rol.nombre_rol` (`recepcionista` → `auxiliar`). |
| PB-02 | 1 | RF17 | Gestión de usuarios y roles (solo administrador) | 57 | ✅ | Protección del último administrador y de los roles base. |
| PB-03 | 2 | RF04 | Registro de propietarios | 14 | ✅ | Con listado, validación y exportación a Excel. |
| PB-04 | 2 | RF04 | Registro de mascotas con código AAMM, peso y vacunación | 28 | ✅ | Código automático `M{AAMM}-XXXX`. |
| PB-05 | 2 | RF04 | Búsqueda en tiempo real de propietarios y mascotas | 33 | ✅ | Autocompletado AJAX con nivel de recurrencia. |
| PB-06 | 2 | RF04 | Edición de propietarios y de mascotas | 28 | ✅ | |
| PB-07 | 3 | RF05 | Calendario diario y semanal | 57 | ✅ | Unifica consulta y peluquería. |
| PB-08 | 3 | RF05 | Citas de consulta médica | 24 | ✅ | Si `hora_fin` viene vacía, se completa con +30 min al guardar. |
| PB-09 | 3 | RF05 | Citas de peluquería con groomer y duración | 28 | ✅ | Guarda duración, precio, condición del pelaje y comisión. |
| PB-10 | 3 | RF05 | Validación de cruces de veterinario y groomer | 14 | ✅ | Detecta solapamiento por rango horario. |
| PB-11 | 3 | RF05 | Cancelación de citas con motivo y liberación del horario | 28 | ✅ | Consulta y peluquería se cancelan con motivo obligatorio desde el calendario (y peluquería también desde Facturación), liberando horario y devolviendo insumos al inventario. |

### Iteración 2

| ID | Sp. | RF | Elemento | Est. (h) | Estado | Observaciones |
|:--|:--:|:--|:--|:-:|:-:|---|
| PB-12 | 4 | RF06 | Consulta médica e historial clínico | 101 | ✅ | 8 tipos de registro, trazabilidad, anulación, adjuntos y PDF. Incluye hospitalización completa. |
| PB-13 | 4 | RF09 | Carga masiva del catálogo por Excel | 93 | ✅ | Valida fila por fila, importa productos, medicamentos, servicios, lote y vencimiento. |
| PB-14 | 4 | RF12 | Recordatorios de vacunación y baño | 68 | ✅ | Marca de "avisado", campana de notificaciones y mensaje de WhatsApp. |
| PB-15 | 5 | RF07 | Récipe médico con medicamentos del catálogo | 92 | ✅ | Modelo `RecetaItem` con dosis, frecuencia, duración e indicaciones; PDF del récipe asociado al registro clínico. |
| PB-16 | 5 | RF08 | Cobro de peluquería por raza, tamaño y pelaje, con comisión del 40 % | 67 | ✅ | Calcula comisión del 40 % automáticamente y ofrece PDF de confirmación para el cliente por WhatsApp. |
| PB-17 | 5 | RF10 | Descuento automático de stock en consulta y peluquería | 75 | ✅ | Descuento transaccional al guardar consulta o cita y devolución al anular/cancelar; registrado en el kardex. |
| PB-18 | 5 | RF15 | Clasificación por colores de clientes recurrentes | 29 | ✅ | Ventana de 12 meses (`Nuevo`, `Ocasional`, `Frecuente`, `VIP`), señales automáticas, comando `recalcular_visitas` e insignias en directorio, búsqueda y facturación. |
| PB-19 | 6 | RF13 | Factura consolidada y registro de ingresos y gastos | 109 | ✅ | `Factura`, `ItemFactura` y `MovimientoCaja`: suma consulta, peluquería y productos sin doble cobro, descuenta stock, genera PDF, permite anular y registra gastos (arriendo, nómina, servicios, compras, otros). |
| PB-20 | 6 | RF14 | Reportes diarios, semanales y mensuales | 84 | ✅ | Módulo `apps/reportes`: desgloses, gráficas, pronósticos, análisis textual, rotación de inventario, vencimientos, comisiones semanales por groomer, balance y PDF. |
| PB-21 | 6 | RF11 | Alertas de stock bajo y de vencimiento por lote | 38 | ✅ | Umbrales del acta (`agotado` = 0, `crítico` < 2, `bajo` < 5) y vencimientos con fecha y `numero_lote` en la campana y filtros de inventario. |

### Resumen por sprint

| Sprint | Fechas | RF | Horas | Avance |
|:-:|:--|:--|:-:|:--|
| 1 | 14/09 – 25/09 | RF16, RF17 | 124 | Cerrado |
| 2 | 28/09 – 09/10 | RF04 | 103 | Cerrado |
| 3 | 13/10 – 23/10 | RF05 | 151 | Cerrado |
| 4 | 26/10 – 06/11 | RF06, RF09, RF12 | 262 | Cerrado |
| 5 | 09/11 – 20/11 | RF07, RF08, RF10, RF15 | 263 | Cerrado |
| 6 | 23/11 – 03/12 | RF13, RF14, RF11 | 231 | Cerrado |

---

## 🐞 Defectos y deuda técnica

### Abiertos

| ID | Prioridad | Descripción | Afecta | Solución propuesta |
|:--|:--:|:--|:--|:--|
| BUG-03 | 🔴 Alta | `datos_respaldo_sqlite.json` (sesiones, hashes de contraseñas y datos de clientes) ya se eliminó del repositorio el 26/11, pero sigue en el historial de git. | Seguridad | Purgarlo del historial con `git filter-repo` y cambiar las contraseñas de esas cuentas. |
| BUG-08 | 🔴 Alta | Los adjuntos clínicos se guardan en el disco del contenedor de Railway (`FileSystemStorage`): se pierden en cada deploy y no se sirven en producción (`static()` solo aplica con `DEBUG=True`). | Historia clínica | Migrar `MEDIA` a almacenamiento externo privado con control de acceso por rol. |
| DT-02 | 🟡 Media | `CitaPeluqueria` repite `nombre_mascota` y `raza` como texto además de la FK a `Mascota`. | Peluquería, reportes | Mostrar siempre los datos de la FK y retirar los campos de texto con una migración de datos. |
| DT-03 | 🟢 Baja | `requirements.txt` y `requirements/prod.txt` duplican la lista de paquetes. | Mantenimiento | Dejar `requirements/prod.txt` como fuente y que `requirements.txt` solo contenga `-r requirements/prod.txt`. |
| DT-04 | 🟢 Baja | `Cita.hora_fin` sigue siendo `NOT NULL` en la base; funciona porque el modelo la completa al guardar. | Agenda | Mantener `completar_hora_fin()` o volver el campo `null=True` si se quiere distinguir "sin hora de fin". |
| DT-05 | 🟢 Baja | Estilos incrustados restantes en algunas plantillas y revisión fina de vistas en pantallas pequeñas (el rediseño del 25/11 ya unificó variables de color, modo día/noche e imágenes WebP). | Interfaz | Terminar de extraer estilos locales a hojas CSS por módulo. |

### Corregidos

| ID | Descripción | Corrección |
|:--|:--|:--|
| BUG-07 | La API de datos de Supabase le daba al rol `anon` lectura y escritura sobre las 37 tablas, sin RLS. | 26/11: RLS activado y permisos quitados (`asegurar_bd`, corre en cada `migrate`). Conviene además apagar la Data API en el panel de Supabase. |
| DT-01 | No había integración continua: el 29/10 llegaron marcas de conflicto a `main`. | `.github/workflows/ci.yml` corre `check`, `makemigrations --check` y `test` con PostgreSQL 16 en cada push y pull request. |
| BUG-01 | El control de permisos leía `request.user.rol` (no existe) y 17 vistas pedían el rol `recepcionista`. | Se lee `id_rol.nombre_rol` y `recepcionista` se traduce a `auxiliar` en `apps/usuarios/permissions.py`. |
| BUG-02 | Migración pendiente en `Venta.usuario`. | Migraciones creadas y fusionadas; `makemigrations --check` limpio. |
| BUG-04 | `hora_fin` obligatoria en la base pero opcional en el formulario. | `Cita.completar_hora_fin()` asigna 30 min por defecto al guardar. |
| BUG-05 | Pruebas que creaban un rol ya existente (llave duplicada). | Pruebas corregidas. |
| BUG-06 | Prueba de recordatorios dependiente de la fecha actual. | Prueba corregida. |
| — | 9 pruebas de peluquería no enviaban la condición del pelaje (obligatoria por PB-16). | Pruebas corregidas. |
| — | Error 500 al agendar peluquería. | Corregido el 15/11. |
| — | Páginas lentas (~2 s) por abrir una conexión nueva a Supabase en cada petición. | Pool de conexiones y menos consultas por página (~0,5 s). |

---

## 👥 Equipo

| Nombre | Rol |
|---|---|
| Jhojan Fernando Cruz Bulla | Director de Proyecto / Scrum Master / Fullstack |
| Oscar Enrique Arias Cardile | Líder Documental / Fullstack |
| Daniel Alejandro Pacheco Villamizar | Líder Tecnológico / Fullstack |
| Abel Stiven Ayala Llanes | Fullstack |
| Jeiner Duván Carvajal Araque | Fullstack / QA |

> Samuel Alexander García Sandoval, David Torres Ovallos y Juan Camilo Guarín Solano se retiraron del equipo en octubre de 2026.

---

## 🏥 Cliente

**Prados Pets**, clínica veterinaria de Cúcuta, representada por **Omar** (propietario), patrocinador y cliente del proyecto.
