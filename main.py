"""
main.py — Task Manager con NiceGUI + SQLite
Arquitectura:
  • TaskRepository  →  persistencia SQLite
  • AppState        →  estado reactivo de la UI
  • TaskDialog      →  formulario crear/editar
  • TaskCard        →  componente visual por tarea
  • MainApp         →  orquestador principal con sidebar
"""

from __future__ import annotations

import asyncio
import sys
from dataclasses import dataclass, field
from typing import Optional

from nicegui import app, ui

# ── Fix Windows: suprimir ConnectionResetError en WebSockets ──────
# En Windows, asyncio usa ProactorEventLoop (IOCP). Cuando el
# navegador cierra o recarga la pestaña, el socket se corta de forma
# abrupta y Windows lanza WinError 10054. Este handler lo silencia
# sin afectar errores reales de la aplicación.
if sys.platform == "win32":
    def _silence_win_connection_reset(loop: asyncio.AbstractEventLoop, context: dict) -> None:
        exc = context.get("exception")
        if isinstance(exc, ConnectionResetError):
            return  # comportamiento normal al cerrar/recargar pestaña
        loop.default_exception_handler(context)

    # Python 3.10+ ya no crea el loop automáticamente — hay que obtenerlo
    # o crearlo explícitamente antes de poder configurarlo.
    try:
        _loop = asyncio.get_event_loop()
    except RuntimeError:
        _loop = asyncio.new_event_loop()
        asyncio.set_event_loop(_loop)
    _loop.set_exception_handler(_silence_win_connection_reset)

from database import Link, Task, TaskRepository

# ══════════════════════════════════════════════════════════════════
#  CONSTANTES
# ══════════════════════════════════════════════════════════════════
PRIORITIES = ["Alta", "Media", "Baja"]
STATUSES   = ["Pendiente", "En progreso", "Completada"]

PRIORITY_COLORS = {
    "Alta":  ("bg-red-500/15",    "text-red-400",    "border-red-500/30"),
    "Media": ("bg-amber-500/15",  "text-amber-400",  "border-amber-500/30"),
    "Baja":  ("bg-emerald-500/15","text-emerald-400","border-emerald-500/30"),
}
STATUS_COLORS = {
    "Pendiente":   ("bg-slate-500/15",   "text-slate-400"),
    "En progreso": ("bg-blue-500/15",    "text-blue-400"),
    "Completada":  ("bg-emerald-500/15", "text-emerald-400"),
}
STATUS_ICONS = {
    "Pendiente":   "radio_button_unchecked",
    "En progreso": "pending",
    "Completada":  "check_circle",
}

# ══════════════════════════════════════════════════════════════════
#  ESTADO DE LA APP  (patrón observable simple)
# ══════════════════════════════════════════════════════════════════
@dataclass
class AppState:
    dark_mode: bool          = True
    filter_category: str     = "Todas"
    filter_status: str       = "Todos"
    search_query: str        = ""


# ══════════════════════════════════════════════════════════════════
#  DIÁLOGO: CREAR / EDITAR TAREA
# ══════════════════════════════════════════════════════════════════
class TaskDialog:
    """
    Formulario modal para crear o editar una tarea.
    Gestión de links dinámica con callbacks.
    """

    def __init__(self, repo: TaskRepository, on_saved_callback):
        self.repo = repo
        self.on_saved = on_saved_callback
        self._editing_task: Optional[Task] = None
        self._link_rows: list[dict]        = []   # [{url_ref, label_ref, container}]
        self._dialog: Optional[ui.dialog]  = None

    # ── API pública ───────────────────────────────────────────────
    def open_create(self) -> None:
        self._editing_task = None
        self._link_rows    = []
        self._build()

    def open_edit(self, task: Task) -> None:
        self._editing_task = task
        self._link_rows    = []
        self._build()

    # ── Construcción del diálogo ──────────────────────────────────
    def _build(self) -> None:
        editing = self._editing_task is not None
        task    = self._editing_task or Task(title="")

        with ui.dialog().props("persistent") as dlg, \
             ui.card().classes("w-[640px] max-w-[96vw] gap-0 p-0 overflow-hidden rounded-2xl"):
            self._dialog = dlg

            # Header
            with ui.row().classes("w-full items-center justify-between px-6 py-4 border-b border-white/10"):
                ui.label("✏️  Editar tarea" if editing else "➕  Nueva tarea").classes(
                    "text-lg font-semibold"
                )
                ui.button(icon="close", on_click=dlg.close).props("flat round dense")

            # Body
            with ui.column().classes("w-full gap-4 p-6"):
                title_input = ui.input(
                    "Título de la tarea *",
                    value=task.title,
                ).classes("w-full").props("outlined dense")

                desc_input = ui.textarea(
                    "Descripción",
                    value=task.description,
                ).classes("w-full").props("outlined dense rows=2")

                with ui.row().classes("w-full gap-3"):
                    cat_input = ui.input(
                        "Categoría",
                        value=task.category,
                    ).classes("flex-1").props("outlined dense")

                    prio_select = ui.select(
                        PRIORITIES,
                        label="Prioridad",
                        value=task.priority,
                    ).classes("flex-1").props("outlined dense")

                    status_select = ui.select(
                        STATUSES,
                        label="Estado",
                        value=task.status,
                    ).classes("flex-1").props("outlined dense")

                # ── Sección links ─────────────────────────────────
                ui.separator()
                with ui.row().classes("w-full items-center justify-between"):
                    ui.label("🔗 Links de referencia").classes("font-medium text-sm")
                    ui.button(
                        icon="add",
                        on_click=lambda: self._add_link_row(links_container),
                    ).props("flat round dense color=primary")

                links_container = ui.column().classes("w-full gap-2")

                # Cargar links existentes al editar
                for lk in task.links:
                    self._add_link_row(links_container, lk.url, lk.label)

            # Footer
            with ui.row().classes("w-full justify-end gap-2 px-6 py-4 border-t border-white/10"):
                ui.button("Cancelar", on_click=dlg.close).props("flat")
                ui.button(
                    "Guardar tarea",
                    icon="save",
                    on_click=lambda: self._save(
                        dlg, task,
                        title_input, desc_input,
                        cat_input, prio_select, status_select,
                    ),
                ).props("color=primary unelevated")

        dlg.open()

    # ── Fila de link dinámica ─────────────────────────────────────
    def _add_link_row(
        self,
        container: ui.column,
        url: str = "",
        label: str = "",
    ) -> None:
        row_data: dict = {}

        with container:
            with ui.row().classes("w-full gap-2 items-center") as row_elem:
                url_ref   = ui.input("URL", value=url).classes("flex-1").props("outlined dense")
                label_ref = ui.input("Etiqueta", value=label).classes("w-32").props("outlined dense")
                ui.button(
                    icon="delete",
                    on_click=lambda r=row_data: self._remove_link_row(r),
                ).props("flat round dense color=negative")
                row_data.update(
                    url_ref=url_ref,
                    label_ref=label_ref,
                    container=row_elem,
                )
        self._link_rows.append(row_data)

    def _remove_link_row(self, row_data: dict) -> None:
        row_data["container"].delete()
        if row_data in self._link_rows:
            self._link_rows.remove(row_data)

    # ── Guardar ───────────────────────────────────────────────────
    def _save(
        self,
        dlg: ui.dialog,
        task: Task,
        title_input, desc_input,
        cat_input, prio_select, status_select,
    ) -> None:
        title = title_input.value.strip()
        if not title:
            ui.notify("El título es obligatorio", type="negative")
            return

        # Recolectar links válidos con comprensión de listas
        links = [
            Link(url=r["url_ref"].value.strip(), label=r["label_ref"].value.strip())
            for r in self._link_rows
            if r["url_ref"].value.strip()
        ]

        task.title       = title
        task.description = desc_input.value.strip()
        task.category    = cat_input.value.strip() or "General"
        task.priority    = prio_select.value
        task.status      = status_select.value
        task.links       = links

        if task.id:
            self.repo.update_task(task)
            ui.notify("✅ Tarea actualizada", type="positive")
        else:
            self.repo.create_task(task)
            ui.notify("✅ Tarea creada", type="positive")

        dlg.close()
        self.on_saved()


# ══════════════════════════════════════════════════════════════════
#  TARJETA DE TAREA
# ══════════════════════════════════════════════════════════════════
class TaskCard:
    """
    Componente visual para una tarea individual.
    Encapsula toda la lógica de presentación y acciones.
    """

    def __init__(
        self,
        task: Task,
        repo: TaskRepository,
        on_change_callback,
        dialog: TaskDialog,
    ):
        self.task    = task
        self.repo    = repo
        self.on_change = on_change_callback
        self.dialog  = dialog
        self._render()

    def _render(self) -> None:
        task = self.task
        p_bg, p_text, p_border = PRIORITY_COLORS.get(task.priority, ("","",""))
        s_bg, s_text = STATUS_COLORS.get(task.status, ("",""))
        s_icon = STATUS_ICONS.get(task.status, "help")

        with ui.card().classes(
            "w-full rounded-xl border p-0 overflow-hidden tf-card "
            "hover:!border-[var(--border-hover)] transition-all duration-200 cursor-default"
        ).props("flat"):

            # Barra de color de prioridad
            with ui.element("div").classes(f"w-full h-1 {p_bg.replace('/15','')}"):
                pass

            with ui.column().classes("w-full gap-3 p-4"):

                # ── Fila superior: título + badges ────────────────
                with ui.row().classes("w-full items-start justify-between gap-2"):
                    with ui.column().classes("gap-1 flex-1"):
                        ui.label(task.title).classes("font-semibold text-base leading-tight tf-text-primary")
                        if task.description:
                            ui.label(task.description).classes(
                                "text-xs leading-relaxed line-clamp-2 tf-text-secondary"
                            )

                    # Badge prioridad
                    ui.badge(task.priority).classes(
                        f"text-xs px-2 py-0.5 rounded-full border "
                        f"{p_bg} {p_text} {p_border}"
                    ).props("outline")

                # ── Badges de estado y categoría ──────────────────
                with ui.row().classes("items-center gap-2 flex-wrap"):
                    with ui.row().classes(f"items-center gap-1 rounded-full px-2 py-0.5 {s_bg}"):
                        ui.icon(s_icon).classes(f"text-sm {s_text}")
                        ui.label(task.status).classes(f"text-xs {s_text}")

                    ui.badge(task.category).classes(
                        "text-xs bg-white/10 text-white/60 border border-white/15 rounded-full"
                    ).props("outline")

                    ui.label(task.created_at[:10]).classes("text-xs tf-text-muted ml-auto")

                # ── Links ─────────────────────────────────────────
                if task.links:
                    ui.separator().classes("tf-border opacity-60")
                    with ui.row().classes("items-center gap-2 flex-wrap"):
                        ui.icon("link").classes("text-sm tf-text-muted")
                        for lk in task.links:
                            ui.button(
                                lk.display_label(),
                                icon="open_in_new",
                                on_click=lambda url=lk.url: self._open_link(url),
                            ).classes(
                                "text-xs bg-blue-500/10 text-blue-400 border border-blue-500/20 "
                                "hover:bg-blue-500/20 rounded-lg px-2 py-0.5"
                            ).props("flat dense no-caps")

                # ── Acciones ──────────────────────────────────────
                ui.separator().classes("tf-border opacity-60")
                with ui.row().classes("w-full items-center gap-1"):
                    # Ciclar estado con callback
                    ui.button(
                        icon=s_icon,
                        on_click=self._cycle_status,
                    ).props("flat round dense").classes(f"{s_text}").tooltip("Cambiar estado")

                    ui.button(
                        icon="open_in_browser",
                        on_click=self._open_all_links,
                    ).props("flat round dense color=primary").tooltip("Abrir todos los links")

                    ui.space()

                    ui.button(
                        icon="edit",
                        on_click=lambda: self.dialog.open_edit(task),
                    ).props("flat round dense").tooltip("Editar")

                    ui.button(
                        icon="delete_outline",
                        on_click=self._confirm_delete,
                    ).props("flat round dense color=negative").tooltip("Eliminar")

    # ── Acciones ──────────────────────────────────────────────────
    @staticmethod
    def _normalize_url(url: str) -> str:
        """Asegura que la URL tenga esquema http/https."""
        if not url.startswith(("http://", "https://")):
            return "https://" + url
        return url

    def _open_link(self, url: str) -> None:
        """Abre un link individual en ventana nueva via JS."""
        url = self._normalize_url(url)
        ui.run_javascript(
            f"window.open({url!r}, '_blank', "
            f"'width=1280,height=800,noopener,noreferrer')"
        )

    def _open_all_links(self) -> None:
        """
        Abre una ventana NiceGUI dedicada (/links/<task_id>) que
        muestra todos los links de la tarea.
        El navegador nunca bloquea esto porque es UNA sola llamada
        a window.open iniciada por el click del usuario.
        """
        if not self.task.links:
            ui.notify("Esta tarea no tiene links", type="warning")
            return

        launcher_url = f"http://localhost:8080/links/{self.task.id}"
        ui.run_javascript(
            f"window.open({launcher_url!r}, '_blank', "
            f"'width=720,height=520,left=200,top=150,"
            f"resizable=yes,scrollbars=yes')"
        )
        ui.notify(f"🔗 Abriendo {len(self.task.links)} link(s)", type="positive")

    def _cycle_status(self) -> None:
        idx        = STATUSES.index(self.task.status)
        new_status = STATUSES[(idx + 1) % len(STATUSES)]
        self.repo.update_status(self.task.id, new_status)
        ui.notify(f"Estado → {new_status}", type="info")
        self.on_change()

    def _confirm_delete(self) -> None:
        with ui.dialog() as confirm_dlg, \
             ui.card().classes("p-6 gap-4 rounded-2xl"):
            ui.label("¿Eliminar esta tarea?").classes("text-lg font-semibold")
            ui.label(f'"{self.task.title}"').classes("text-sm text-white/60")
            ui.label("Esta acción no se puede deshacer.").classes("text-xs text-red-400")
            with ui.row().classes("justify-end gap-2 w-full"):
                ui.button("Cancelar", on_click=confirm_dlg.close).props("flat")
                ui.button(
                    "Eliminar",
                    icon="delete",
                    on_click=lambda: self._do_delete(confirm_dlg),
                ).props("color=negative unelevated")
        confirm_dlg.open()

    def _do_delete(self, dlg: ui.dialog) -> None:
        self.repo.delete_task(self.task.id)
        ui.notify("🗑️ Tarea eliminada", type="negative")
        dlg.close()
        self.on_change()


# ══════════════════════════════════════════════════════════════════
#  APP PRINCIPAL
# ══════════════════════════════════════════════════════════════════
class MainApp:
    """
    Orquestador principal.
    Controla: layout, sidebar, filtros, grid de tarjetas y stats.
    """

    def __init__(self):
        self.repo    = TaskRepository()
        self.state   = AppState()
        self.dialog  = TaskDialog(self.repo, self._refresh)
        self._cards_container: Optional[ui.element] = None
        self._stats_labels: dict                     = {}
        self._dark                                   = None
        self._drawer                                 = None

    # ── Punto de entrada ──────────────────────────────────────────
    def build(self) -> None:
        self._dark = ui.dark_mode(value=self.state.dark_mode)
        self._setup_styles()

        with ui.header().classes("items-center justify-between px-6 py-3"):
            self._build_header()

        with ui.left_drawer(value=True).classes("pt-4") as self._drawer:
            self._build_sidebar()

        with ui.column().classes("w-full gap-6 p-6 max-w-6xl mx-auto"):
            self._build_stats()
            self._build_filters()
            self._cards_container = ui.column().classes("w-full gap-3")
            self._render_cards()

    # ── Header ────────────────────────────────────────────────────
    def _build_header(self) -> None:
        with ui.row().classes("items-center gap-3"):
            ui.button(
                icon="menu",
                on_click=self._toggle_sidebar,
            ).props("flat round dense").tooltip("Mostrar / ocultar panel")
            ui.icon("task_alt").classes("text-2xl text-blue-400")
            ui.label("TaskFlow").classes("text-xl font-bold tracking-tight")

        with ui.row().classes("items-center gap-2"):
            ui.button(
                icon="add",
                text="Nueva tarea",
                on_click=self.dialog.open_create,
            ).props("unelevated color=primary no-caps").classes("rounded-xl")

            # El ícono refleja el modo ACTUAL (lo que verás al hacer click)
            theme_icon = "light_mode" if self.state.dark_mode else "dark_mode"
            theme_tip   = "Cambiar a modo claro" if self.state.dark_mode else "Cambiar a modo oscuro"
            ui.button(
                icon=theme_icon,
                on_click=self._toggle_dark,
            ).props("flat round").tooltip(theme_tip)

    # ── Sidebar ───────────────────────────────────────────────────
    def _build_sidebar(self) -> None:
        ui.label("FILTROS").classes("text-xs font-bold tf-text-muted px-4 mb-2 tracking-widest")

        # Filtro por estado
        ui.label("Estado").classes("text-xs tf-text-secondary px-4 mt-4 mb-1")
        status_options = ["Todos"] + STATUSES
        for opt in status_options:
            is_active = self.state.filter_status == opt
            s_bg, s_text = STATUS_COLORS.get(opt, ("", ""))

            def make_status_cb(o):
                def cb():
                    self.state.filter_status = o
                    self._refresh()
                return cb

            with ui.row().classes(
                f"w-full items-center gap-2 px-4 py-2 rounded-lg cursor-pointer "
                f"{'tf-sidebar-active' if is_active else 'hover:!bg-black/5 dark:hover:!bg-white/5'}"
            ).on("click", make_status_cb(opt)):
                icon = STATUS_ICONS.get(opt, "filter_list")
                ui.icon(icon).classes(f"text-sm {s_text if is_active else 'text-white/40'}")
                ui.label(opt).classes(
                    f"text-sm tf-text-primary" if is_active else "text-sm tf-text-secondary"
                )

        # Filtro por categoría
        ui.separator().classes("opacity-10 my-3")
        ui.label("Categoría").classes("text-xs tf-text-secondary px-4 mb-1")

        cats = ["Todas"] + self.repo.get_categories()
        for cat in cats:
            is_active = self.state.filter_category == cat

            def make_cat_cb(c):
                def cb():
                    self.state.filter_category = c
                    self._refresh()
                return cb

            with ui.row().classes(
                f"w-full items-center gap-2 px-4 py-2 rounded-lg cursor-pointer "
                f"{'tf-sidebar-active' if is_active else 'hover:!bg-black/5 dark:hover:!bg-white/5'}"
            ).on("click", make_cat_cb(cat)):
                ui.icon("folder").classes(f"text-sm {'text-blue-400' if is_active else 'text-white/40'}")
                ui.label(cat).classes(
                    f"text-sm tf-text-primary" if is_active else "text-sm tf-text-secondary"
                )

        # Stats al fondo del sidebar
        ui.separator().classes("opacity-10 my-3")
        ui.label("RESUMEN").classes("text-xs font-bold tf-text-muted px-4 mb-2 tracking-widest")
        stats = self.repo.get_stats()
        stat_items = [
            ("Total", stats["total"],    "text-white"),
            ("Pendientes", stats["pendiente"], "text-amber-400"),
            ("En progreso", stats["progreso"],  "text-blue-400"),
            ("Completadas", stats["completas"], "text-emerald-400"),
        ]
        for label, val, color in stat_items:
            with ui.row().classes("w-full items-center justify-between px-4 py-1"):
                ui.label(label).classes("text-xs tf-text-secondary")
                ui.label(str(val)).classes(f"text-sm font-bold {color}")

    # ── Stats cards ───────────────────────────────────────────────
    def _build_stats(self) -> None:
        stats = self.repo.get_stats()
        stat_defs = [
            ("task_alt",   "Total",      stats["total"],    "text-white",       "bg-white/5"),
            ("pending",    "En progreso",stats["progreso"],  "text-blue-400",   "bg-blue-500/10"),
            ("check_circle","Completadas",stats["completas"],"text-emerald-400","bg-emerald-500/10"),
            ("schedule",   "Pendientes", stats["pendiente"],"text-amber-400",  "bg-amber-500/10"),
        ]
        with ui.grid(columns=4).classes("w-full gap-3"):
            for icon, label, val, color, bg in stat_defs:
                with ui.card().classes(
                    f"rounded-xl border border-white/10 p-4 {bg}"
                ).props("flat"):
                    with ui.row().classes("items-center gap-2 mb-1"):
                        ui.icon(icon).classes(f"text-lg {color}")
                        ui.label(label).classes("text-xs tf-text-secondary")
                    ui.label(str(val)).classes(f"text-3xl font-bold {color}")

    # ── Barra de búsqueda / filtros ───────────────────────────────
    def _build_filters(self) -> None:
        with ui.row().classes("w-full items-center gap-3"):
            ui.input(
                placeholder="🔍  Buscar tareas...",
                on_change=self._on_search,
            ).classes("flex-1").props("outlined dense clearable")

            ui.select(
                ["Más recientes", "Prioridad", "Título"],
                label="Ordenar",
                value="Más recientes",
            ).classes("w-40").props("outlined dense")

    def _on_search(self, e) -> None:
        self.state.search_query = e.value or ""
        self._render_cards()

    # ── Grid de tarjetas ──────────────────────────────────────────
    def _render_cards(self) -> None:
        if self._cards_container is None:
            return
        self._cards_container.clear()

        tasks = self.repo.get_all_tasks(
            category=self.state.filter_category,
            status=self.state.filter_status,
        )

        # Filtro de búsqueda con comprensión de listas
        query = self.state.search_query.lower()
        if query:
            tasks = [
                t for t in tasks
                if query in t.title.lower() or query in t.description.lower()
            ]

        with self._cards_container:
            if not tasks:
                with ui.column().classes("w-full items-center py-16 gap-3"):
                    ui.icon("inbox").classes("text-6xl tf-text-muted")
                    ui.label("Sin tareas").classes("text-lg tf-text-secondary")
                    ui.label("Crea tu primera tarea con el botón +").classes(
                        "text-sm tf-text-muted"
                    )
            else:
                with ui.grid(columns=2).classes("w-full gap-3"):
                    for task in tasks:
                        TaskCard(task, self.repo, self._refresh, self.dialog)

    # ── Refresh completo ──────────────────────────────────────────
    def _refresh(self) -> None:
        ui.navigate.reload()

    # ── Toggle sidebar ───────────────────────────────────────────
    def _toggle_sidebar(self) -> None:
        if self._drawer:
            self._drawer.toggle()

    # ── Toggle dark/light ─────────────────────────────────────────
    def _toggle_dark(self) -> None:
        self.state.dark_mode = not self.state.dark_mode
        self._dark.set_value(self.state.dark_mode)
        # Guardar preferencia en storage del navegador y recargar
        # para que las CSS variables y clases body--dark/light se apliquen
        mode = "dark" if self.state.dark_mode else "light"
        icon = "light_mode" if self.state.dark_mode else "dark_mode"
        ui.run_javascript(f"localStorage.setItem('tf_theme', '{mode}')")

    # ── Estilos globales ──────────────────────────────────────────
    def _setup_styles(self) -> None:
        ui.add_head_html("""
        <style>
          /* ── Tokens dark ── */
          body.body--dark {
            --bg-page:    #090909;
            --bg-surface: #141414;
            --bg-card:    #1c1c1c;
            --bg-sidebar: #101010;
            --bg-header:  #0d0d0d;
            --border:     rgba(255,255,255,0.08);
            --border-hover: rgba(255,255,255,0.18);
            --text-primary:   #f0f0f0;
            --text-secondary: rgba(240,240,240,0.55);
            --text-muted:     rgba(240,240,240,0.28);
            --scrollbar-thumb: rgba(255,255,255,0.14);
          }
          /* ── Tokens light ── */
          body.body--light {
            --bg-page:    #f4f5f7;
            --bg-surface: #ffffff;
            --bg-card:    #ffffff;
            --bg-sidebar: #ffffff;
            --bg-header:  #ffffff;
            --border:     rgba(0,0,0,0.09);
            --border-hover: rgba(0,0,0,0.22);
            --text-primary:   #111111;
            --text-secondary: rgba(17,17,17,0.55);
            --text-muted:     rgba(17,17,17,0.32);
            --scrollbar-thumb: rgba(0,0,0,0.18);
          }

          body { font-family: 'Inter', sans-serif !important; }

          /* Fondo de página */
          .nicegui-content { background: var(--bg-page) !important; min-height: 100vh; }

          /* Cards de Quasar */
          .body--dark  .q-card  { background: var(--bg-card)    !important; }
          .body--light .q-card  { background: var(--bg-surface)  !important;
                                   box-shadow: 0 1px 3px rgba(0,0,0,0.08) !important; }

          /* Drawer / sidebar */
          .body--dark  .q-drawer { background: var(--bg-sidebar) !important; }
          .body--light .q-drawer { background: var(--bg-sidebar) !important;
                                    border-right: 1px solid var(--border) !important; }

          /* Header */
          .body--dark  .q-header { background: var(--bg-header) !important;
                                    border-bottom: 1px solid var(--border) !important; }
          .body--light .q-header { background: var(--bg-header) !important;
                                    border-bottom: 1px solid var(--border) !important;
                                    box-shadow: 0 1px 4px rgba(0,0,0,0.06) !important; }

          /* Inputs */
          .body--light .q-field__control { background: #f9fafb !important; }
          .body--light .q-field__label   { color: rgba(0,0,0,0.5) !important; }
          .body--light .q-field__native  { color: #111 !important; }

          /* Separadores */
          .body--light .q-separator { background: rgba(0,0,0,0.1) !important; }

          /* Scrollbar */
          ::-webkit-scrollbar { width: 4px; }
          ::-webkit-scrollbar-track { background: transparent; }
          ::-webkit-scrollbar-thumb { background: var(--scrollbar-thumb, rgba(255,255,255,0.14));
                                       border-radius: 4px; }

          /* Utilidades */
          .line-clamp-2 {
            display: -webkit-box;
            -webkit-line-clamp: 2;
            -webkit-box-orient: vertical;
            overflow: hidden;
          }

          /* Texto adaptivo — usado en tarjetas */
          .body--light .tf-text-primary   { color: #111111 !important; }
          .body--light .tf-text-secondary { color: rgba(17,17,17,0.55) !important; }
          .body--light .tf-text-muted     { color: rgba(17,17,17,0.35) !important; }
          .body--light .tf-border         { border-color: rgba(0,0,0,0.10) !important; }
          .body--light .tf-card           { background: #ffffff !important;
                                             border-color: rgba(0,0,0,0.09) !important; }
          .body--light .tf-sidebar-item   { color: rgba(17,17,17,0.65) !important; }
          .body--light .tf-sidebar-active { background: rgba(0,0,0,0.07) !important;
                                             color: #111 !important; }
          .body--dark  .tf-sidebar-active { background: rgba(255,255,255,0.10) !important; }
        </style>
        <link rel="preconnect" href="https://fonts.googleapis.com">
        <link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap" rel="stylesheet">
        """)


# ══════════════════════════════════════════════════════════════════
#  VENTANA DE LINKS  —  /links/{task_id}
# ══════════════════════════════════════════════════════════════════
@ui.page("/links/{task_id}")
def links_window(task_id: int) -> None:
    """
    Ventana dedicada que lista todos los links de una tarea.
    Se abre como popup desde TaskCard._open_all_links().
    El usuario hace click en cada link → se abre en nueva pestaña
    desde AQUÍ (acción directa del usuario = nunca bloqueado).
    """
    repo  = TaskRepository()
    tasks = repo.get_all_tasks()

    # Buscar la tarea por id con comprensión de listas
    matching = [t for t in tasks if t.id == task_id]

    ui.dark_mode(value=True)
    ui.add_head_html("""
    <style>
      body { font-family: 'Inter', sans-serif !important; margin: 0; }
      .nicegui-content { background: #0a0a0a; min-height: 100vh; }
    </style>
    <link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap" rel="stylesheet">
    """)

    with ui.column().classes("w-full max-w-lg mx-auto p-6 gap-4"):

        # ── Tarea no encontrada ───────────────────────────────────
        if not matching:
            with ui.column().classes("items-center py-16 gap-3"):
                ui.icon("error_outline").classes("text-5xl text-red-400")
                ui.label("Tarea no encontrada").classes("text-lg font-semibold")
                ui.label(f"No existe una tarea con id={task_id}").classes(
                    "text-sm text-white/50"
                )
            return

        task = matching[0]

        # ── Header ────────────────────────────────────────────────
        with ui.row().classes("w-full items-center gap-3"):
            ui.icon("task_alt").classes("text-2xl text-blue-400")
            with ui.column().classes("gap-0 flex-1"):
                ui.label(task.title).classes("text-lg font-bold leading-tight")
                ui.label(f"{len(task.links)} link(s) · {task.category}").classes(
                    "text-xs text-white/40"
                )

        ui.separator().classes("tf-border opacity-60")

        # ── Sin links ─────────────────────────────────────────────
        if not task.links:
            with ui.column().classes("items-center py-10 gap-2"):
                ui.icon("link_off").classes("text-4xl text-white/20")
                ui.label("Esta tarea no tiene links registrados").classes(
                    "text-sm text-white/40"
                )
            return

        # ── Lista de links ────────────────────────────────────────
        for lk in task.links:
            url   = lk.url if lk.url.startswith(("http://", "https://")) else "https://" + lk.url
            label = lk.label if lk.label else lk.url

            with ui.card().classes(
                "w-full rounded-xl border border-white/10 p-0 overflow-hidden "
                "hover:border-blue-500/40 transition-all duration-200"
            ).props("flat"):
                with ui.row().classes("w-full items-center gap-3 px-4 py-3"):
                    ui.icon("open_in_new").classes("text-blue-400 text-lg shrink-0")
                    with ui.column().classes("gap-0 flex-1 overflow-hidden"):
                        ui.label(label).classes("text-sm font-medium text-white leading-tight")
                        ui.label(url).classes("text-xs text-white/35 truncate")
                    ui.button(
                        "Abrir",
                        on_click=lambda u=url: ui.run_javascript(
                            f"window.open({u!r}, '_blank', 'noopener,noreferrer')"
                        ),
                    ).props("unelevated color=primary no-caps dense").classes(
                        "shrink-0 rounded-lg px-3"
                    )

        # ── Botón abrir todos — desde esta ventana nunca se bloquea ──
        if len(task.links) > 1:
            ui.separator().classes("tf-border opacity-60")

            def open_all_from_launcher() -> None:
                urls = [
                    lk.url if lk.url.startswith(("http://", "https://")) else "https://" + lk.url
                    for lk in task.links
                ]
                js = "\n".join(
                    f"window.open({u!r}, '_blank', 'noopener,noreferrer');"
                    for u in urls
                )
                ui.run_javascript(js)
                ui.notify("✅ Todos los links abiertos", type="positive")

            ui.button(
                f"Abrir los {len(task.links)} links a la vez",
                icon="open_in_browser",
                on_click=open_all_from_launcher,
            ).props("unelevated color=primary no-caps").classes("w-full rounded-xl")


# ══════════════════════════════════════════════════════════════════
#  ENTRY POINT
# ══════════════════════════════════════════════════════════════════
@ui.page("/")
def index():
    main_app = MainApp()
    main_app.build()


if __name__ in {"__main__", "__mp_main__"}:
    ui.run(
        title="TaskFlow",
        dark=True,
        port=8080,
        favicon="✅",
        reload=False,
    )