# ✅ TaskFlow — NiceGUI + SQLite

Gestor de tareas con interfaz web moderna construido en **Python puro**.  
Sin JavaScript, sin frameworks frontend, sin configuración compleja.

![Python](https://img.shields.io/badge/Python-3.11%2B-blue?logo=python)
![NiceGUI](https://img.shields.io/badge/NiceGUI-3.11-green)
![SQLite](https://img.shields.io/badge/SQLite-3-lightblue?logo=sqlite)
![License](https://img.shields.io/badge/License-MIT-yellow)

---

## Capturas

| Dark mode | Light mode |
|-----------|------------|
| Sidebar con filtros, stats cards, tarjetas de tareas | Mismo layout con tema claro completo |

---

## Características

- **Gestión de tareas** — crear, editar, eliminar con título, descripción, categoría, prioridad y estado
- **Links por tarea** — agrega URLs de referencia con etiqueta personalizada
- **Abrir links** — ventana dedicada que abre todos los links de una tarea sin bloqueos del navegador
- **Sidebar colapsable** — filtros por estado y categoría, resumen de stats
- **Dark / Light mode** — toggle instantáneo con sistema de CSS variables
- **Búsqueda en tiempo real** — filtra por título y descripción
- **Persistencia SQLite** — base de datos local, sin servidor externo
- **Compatible con Windows** — fix incluido para `WinError 10054` en Python 3.10+

---

## Stack técnico

| Capa | Tecnología |
|------|-----------|
| UI | [NiceGUI](https://nicegui.io) 3.11 + Quasar + Tailwind CSS |
| Backend | Python 3.11+ con `asyncio` |
| Base de datos | SQLite 3 vía módulo estándar `sqlite3` |
| Estilos | CSS variables + clases `tf-*` adaptivas dark/light |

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

# 2. Crear entorno virtual (recomendado)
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
├── main.py          # App principal — UI, layout, componentes
├── database.py      # Capa de datos — TaskRepository, dataclasses Task y Link
├── tasks.db         # Base de datos SQLite (se crea automáticamente)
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
  └── create_task()     CRUD completo con context managers SQLite
  └── get_all_tasks()   Batch load de links (evita problema N+1)
  └── get_stats()

AppState                main.py
  └── dark_mode         Estado reactivo de la UI
  └── filter_*

TaskDialog              main.py
  └── open_create()     Formulario modal con links dinámicos
  └── open_edit()       Callbacks para agregar/eliminar filas de links

TaskCard                main.py
  └── _render()         Componente visual por tarea
  └── _open_all_links() Abre ventana /links/{id} como popup

MainApp                 main.py
  └── build()           Orquestador — header, sidebar, grid
  └── _toggle_sidebar() Colapsar/expandir drawer
  └── _toggle_dark()    Cambiar tema dark/light
```

### Patrón callback

Los componentes se comunican hacia arriba mediante callbacks, sin acoplamiento directo:

```python
# TaskDialog recibe un callback, no conoce MainApp
dialog = TaskDialog(repo, on_saved_callback=self._refresh)

# TaskCard igual
TaskCard(task, repo, on_change_callback=self._refresh, dialog=dialog)
```

### Ventana de links

Para evitar el bloqueo del popup blocker del navegador al abrir múltiples URLs, se usa una **ruta intermedia** servida por NiceGUI:

```
Click "abrir todos"
    → window.open('/links/{task_id}')   ← UNA ventana, nunca bloqueada
        → página lista todos los links
            → usuario abre cada uno individualmente
            → o botón "abrir todos" desde allí (acción directa = permitida)
```

---

## Conceptos Python aplicados

| Concepto | Dónde |
|----------|-------|
| `@dataclass` con tipado | `Task`, `Link`, `AppState` en `database.py` |
| Comprensión de listas | Batch insert de links, filtros, generación de JS |
| Context managers | Conexiones SQLite en `TaskRepository` |
| Closures / callbacks | `make_status_cb()`, `make_cat_cb()` en sidebar |
| `@staticmethod` | `_normalize_url()`, `_row_to_task()` |
| Parámetros por defecto en lambda | `lambda u=url: ...` para evitar bug de cierre |
| `dataclass` `field(default_factory=...)` | Listas mutables seguras en dataclasses |

---

## Uso

### Crear una tarea

1. Click en **+ Nueva tarea** (header)
2. Completa título, descripción, categoría, prioridad y estado
3. Agrega links con **+** — cada link tiene URL y etiqueta opcional
4. Click **Guardar tarea**

### Abrir links de una tarea

- Click en el botón de link individual para abrir uno solo
- Click en el ícono 🌐 de la tarjeta para abrir la ventana con todos los links

### Filtrar tareas

Usa el **sidebar izquierdo** para filtrar por estado o categoría.  
El botón ☰ en el header colapsa/expande el sidebar.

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

[![LinkedIn](https://img.shields.io/badge/LinkedIn-Nicolás%20Cano-0077B5?logo=linkedin)](https://www.linkedin.com/in/nicolás-andrés-cano-leal)