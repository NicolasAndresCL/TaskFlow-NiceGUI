# ✅ TaskFlow — NiceGUI + SQLite + Tailwind

Gestor de tareas con interfaz web moderna construido en **Python puro**.  
Sin JavaScript, sin frameworks frontend, sin configuración compleja.

![Python](https://img.shields.io/badge/Python-3.11%2B-blue?logo=python)
![NiceGUI](https://img.shields.io/badge/NiceGUI-3.11-green)
![Tailwind](https://img.shields.io/badge/Tailwind-CDN_v3-38bdf8?logo=tailwindcss)
![SQLite](https://img.shields.io/badge/SQLite-3-lightblue?logo=sqlite)
![License](https://img.shields.io/badge/License-MIT-yellow)

---

## Características

- **Gestión de tareas** — crear, editar, eliminar con título, descripción, categoría, prioridad y estado
- **Links por tarea** — agrega URLs de referencia con etiqueta personalizada
- **Abrir links** — ventana dedicada que abre todos los links sin bloqueos del navegador
- **Sidebar colapsable** — filtros por estado y categoría, resumen de stats, toggle con ☰
- **Dark / Light mode** — CSS variables dinámicas `body--dark / body--light`
- **Animaciones** — slideUp en cascada, bounceIn en dialogs, hover con translateY y scale
- **Búsqueda en tiempo real** — filtra por título y descripción sin recargar la página
- **Refresh in-place** — filtros y estado persisten sin `navigate.reload()`
- **Persistencia SQLite** — base de datos local, sin servidor externo
- **Logging** — archivo `taskflow.log` + consola con niveles DEBUG/INFO/ERROR
- **Compatible con Windows** — fix `WinError 10054` vía `@app.on_startup` + `get_running_loop()`

---

## Stack técnico

| Capa | Tecnología |
|------|-----------|
| UI | [NiceGUI](https://nicegui.io) 3.11 + Quasar |
| Estilos | Tailwind CDN v3 JIT + CSS variables `tf-*` |
| Backend | Python 3.11+ con `asyncio` |
| Base de datos | SQLite 3 — módulo estándar `sqlite3` |
| Logging | `logging` estándar — archivo + consola |

---

## Instalación

### Requisitos

- Python **3.11** o **3.12** (recomendado)
  > ⚠️ Python 3.14 es pre-release. Funciona con el fix incluido, pero se recomienda 3.11/3.12 para producción.

### Pasos

```bash
# 1. Clonar el repositorio
git clone https://github.com/tu-usuario/taskflow-nicegui.git
cd taskflow-nicegui

# 2. Crear entorno virtual
python -m venv .venv

# Windows
.venv\Scripts\activate

# Linux / Mac
source .venv/bin/activate

# 3. Instalar dependencias
pip install nicegui

# 4. Ejecutar
python main.py
```

Abre el navegador en **http://localhost:8080**

---

## Estructura del proyecto

```
taskflow-nicegui/
│
├── main.py          # App principal — UI, layout, componentes, logging
├── database.py      # Capa de datos — TaskRepository, dataclasses Task y Link
├── tasks.db         # Base de datos SQLite (se crea automáticamente)
├── taskflow.log     # Log de ejecución (generado en runtime, ignorado por git)
│
├── README.md
├── .gitignore
└── requirements.txt
```

---

## Arquitectura

El proyecto sigue el patrón **Repository + Component** con clases de responsabilidad única:

```
TaskRepository          database.py
  └── create_task()     CRUD con context managers SQLite
  └── get_all_tasks()   Batch load de links (evita N+1)
  └── get_stats()

AppState                main.py
  └── dark_mode         Estado reactivo persistente entre refreshes
  └── filter_category   Persiste gracias al refresh in-place
  └── filter_status

TaskDialog              main.py
  └── open_create()     Modal con links dinámicos y animación slideUp
  └── open_edit()       Callbacks para agregar/eliminar filas

TaskCard                main.py
  └── _render()         Componente visual con Tailwind + micro-interacciones
  └── _open_all_links() Ventana /links/{id} — sin popup blocker

MainApp                 main.py
  └── build()           Orquestador — header, sidebar, grid
  └── _refresh()        Refresh in-place (sidebar + cards, sin reload)
  └── _toggle_sidebar() Colapsar/expandir drawer
  └── _toggle_dark()    Cambiar tema dark/light
```

### Refresh in-place

El filtrado del sidebar funciona sin recargar la página, preservando el `AppState`:

```python
def _refresh(self) -> None:
    # Re-renderiza solo los componentes afectados
    self._sidebar_container.clear()
    self._build_sidebar()   # muestra ítem activo correcto
    self._render_cards()    # aplica filtros del estado actual
```

> **Por qué importa:** `ui.navigate.reload()` destruía el `AppState` en cada click,
> reiniciando los filtros a sus valores por defecto. El refresh in-place los preserva.

### Ventana de links

```
Click "abrir todos"
    → window.open('/links/{task_id}')   ← UNA ventana, nunca bloqueada
        → página NiceGUI lista los links
            → usuario abre cada uno (acción directa = nunca bloqueada)
```

### Windows exception handler

```python
@app.on_startup              # hook de NiceGUI/uvicorn
async def _apply_win_fix():
    loop = asyncio.get_running_loop()   # loop REAL de uvicorn
    loop.set_exception_handler(...)     # silencia WinError 10054
```

---

## Animaciones Tailwind

| Clase CSS | Efecto | Aplicado en |
|-----------|--------|-------------|
| `animate-[slideUp_...]` | Entra desde abajo + fade | Tarjetas al cargar |
| `animate-[bounceIn_...]` | Escala con rebote | Dialogs, números de stats |
| `animate-[fadeIn_...]` | Fade suave | Estado vacío, filas de links |
| `tf-card-hover` | `translateY(-2px)` + sombra | Hover sobre tarjetas |
| `tf-icon-btn` | `scale(1.13)` / `scale(0.93)` | Hover/click en botones |
| `tf-link-pill` | Fondo + `scale(1.04)` | Hover sobre links |
| `tf-stat-card` | `translateY(-3px)` + sombra | Hover sobre stats |

---

## Conceptos Python aplicados

| Concepto | Dónde |
|----------|-------|
| `@dataclass` con tipado | `Task`, `Link`, `AppState` |
| Comprensión de listas | Batch insert, filtros, delays de animación, JS |
| Context managers | Conexiones SQLite en `TaskRepository` |
| Closures / callbacks | `make_status_cb()`, `make_cat_cb()` — definidos antes del loop |
| `@staticmethod` | `_normalize_url()`, `_row_to_task()` |
| `lambda` con default arg | `lambda u=url: ...` — evita bug de closure en loops |
| `@app.on_startup` | Hook async de NiceGUI para configurar el event loop real |
| `logging` estándar | Niveles DEBUG/INFO/ERROR/CRITICAL con handlers múltiples |
| `try/except` con `exc_info` | Captura y loguea tracebacks completos |

---

## Uso

### Crear una tarea

1. Click en **+ Nueva tarea** (header)
2. Completa título, descripción, categoría, prioridad y estado
3. Agrega links con **+** — cada link tiene URL y etiqueta opcional
4. Click **Guardar**

### Abrir links de una tarea

- Click en el link individual para abrirlo directamente
- Click en 🌐 para abrir la ventana con todos los links de la tarea

### Filtrar tareas

- Usa el **sidebar izquierdo** — filtra por estado o categoría
- El botón **☰** en el header colapsa/expande el sidebar
- La **barra de búsqueda** filtra en tiempo real por título y descripción

### Logs

```bash
# Ver logs en tiempo real
tail -f taskflow.log

# Solo errores
grep ERROR taskflow.log
```

---

## requirements.txt

```
nicegui>=3.11.0
```

---

## Licencia

MIT — libre para uso personal y comercial.

---

## Autor

**Nicolás Andrés Cano Leal**  
*LiveOps & BizOps | Python Backend Developer | Data Automation*  
Rancagua, Región del Libertador General Bernardo O'Higgins, Chile

[![LinkedIn](https://img.shields.io/badge/LinkedIn-Nicolás%20Cano-0077B5?logo=linkedin)](https://www.linkedin.com/in/nicolas-andres-cano-leal)