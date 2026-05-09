"""
main.py — Task Manager con NiceGUI + SQLite + Tailwind CDN v3
"""

from __future__ import annotations

import asyncio
import logging
import sys
import traceback
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

# ══════════════════════════════════════════════════════════════════
#  LOGGING — archivo + consola con nivel y timestamp
# ══════════════════════════════════════════════════════════════════
LOG_FILE = Path(__file__).parent / "taskflow.log"

logging.basicConfig(
    level=logging.DEBUG,
    format="%(asctime)s  %(levelname)-8s  %(name)s — %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
    handlers=[
        # Consola: solo WARNING+ para no saturar
        logging.StreamHandler(sys.stdout),
        # Archivo: todo (DEBUG+) con rotación manual si crece mucho
        logging.FileHandler(LOG_FILE, encoding="utf-8"),
    ],
)
# Silenciar loggers muy verbosos de librerías externas
logging.getLogger("uvicorn.access").setLevel(logging.WARNING)
logging.getLogger("uvicorn.error").setLevel(logging.WARNING)
logging.getLogger("watchfiles").setLevel(logging.ERROR)

log = logging.getLogger("taskflow")
log.info("=" * 60)
log.info("TaskFlow arrancando — Python %s  |  %s", sys.version.split()[0], sys.platform)
log.info("Log guardado en: %s", LOG_FILE)

from nicegui import app, ui

try:
    from database import Link, Task, TaskRepository
    log.info("✅ database.py importado correctamente")
except Exception as _db_err:
    log.critical("❌ No se pudo importar database.py: %s", _db_err, exc_info=True)
    sys.exit(1)

# ══════════════════════════════════════════════════════════════════
#  FIX WINDOWS — WinError 10054 / CancelledError
# ══════════════════════════════════════════════════════════════════
# En Windows, asyncio usa ProactorEventLoop. Al cerrar/recargar el
# navegador, el socket WebSocket se corta abruptamente y Windows lanza
# WinError 10054 o CancelledError. Son comportamientos normales —
# no errores reales — pero Python los eleva como excepciones.
#
# SOLUCIÓN: registrar el handler en app.on_startup (hook de NiceGUI/
# uvicorn) para asegurarnos de actuar sobre el loop REAL que uvicorn
# crea internamente, no uno temporal del nivel de módulo.
if sys.platform == "win32":
    # Tipos de excepción que son ruido normal en Windows
    _WIN_NOISE: tuple = (
        ConnectionResetError,   # WinError 10054 — cliente cerró el socket
        ConnectionAbortedError, # WinError 10053 — conexión abortada
        asyncio.CancelledError, # tarea cancelada al cerrar WebSocket
        BrokenPipeError,        # pipe roto al recargar página
    )

    def _win_exception_handler(
        loop: asyncio.AbstractEventLoop, context: dict
    ) -> None:
        """
        Handler global del event loop para Windows.
        Silencia excepciones de red normales; loguea todo lo demás.
        """
        exc = context.get("exception")
        msg = context.get("message", "sin mensaje")

        if isinstance(exc, _WIN_NOISE):
            # Ruido normal — solo log en DEBUG para no saturar consola
            log.debug(
                "WIN_NOISE ignorado: %s — %s",
                type(exc).__name__, msg
            )
            return

        # Cualquier otro error sí lo mostramos completo
        tb = (
            "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))
            if exc else "(sin traceback)"
        )
        log.error("Error en event loop: %s | %s", msg, tb)
        loop.default_exception_handler(context)

    @app.on_startup
    async def _apply_win_exception_handler() -> None:
        """
        Se ejecuta cuando uvicorn ya levantó el loop real.
        get_running_loop() garantiza que actuamos sobre ESE loop.
        """
        try:
            loop = asyncio.get_running_loop()
            loop.set_exception_handler(_win_exception_handler)
            log.info("✅ Windows exception handler registrado en loop %s", id(loop))
        except Exception as e:
            log.error("❌ No se pudo registrar exception handler: %s", e, exc_info=True)

PRIORITIES = ["Alta", "Media", "Baja"]
STATUSES   = ["Pendiente", "En progreso", "Completada"]

PRIORITY_COLORS = {
    "Alta":  ("bg-red-500/10",     "text-red-400",     "border-red-500/25"),
    "Media": ("bg-amber-500/10",   "text-amber-400",   "border-amber-500/25"),
    "Baja":  ("bg-emerald-500/10", "text-emerald-400", "border-emerald-500/25"),
}
PRIORITY_BAR = {"Alta": "bg-red-500", "Media": "bg-amber-500", "Baja": "bg-emerald-500"}
STATUS_COLORS = {
    "Pendiente":   ("bg-slate-500/10",   "text-slate-400"),
    "En progreso": ("bg-blue-500/10",    "text-blue-400"),
    "Completada":  ("bg-emerald-500/10", "text-emerald-400"),
}
STATUS_ICONS = {
    "Pendiente": "radio_button_unchecked",
    "En progreso": "pending",
    "Completada": "check_circle",
}

TW_HEAD = """
<script src="https://cdn.tailwindcss.com"></script>
<script>
  tailwind.config = {
    darkMode: 'class',
    theme: {
      extend: {
        fontFamily: { sans: ['Inter', 'sans-serif'] },
        animation: {
          'fade-in':   'fadeIn .25s ease-out both',
          'slide-up':  'slideUp .3s cubic-bezier(.16,1,.3,1) both',
          'bounce-in': 'bounceIn .4s cubic-bezier(.34,1.56,.64,1) both',
        },
        keyframes: {
          fadeIn:   { from:{ opacity:'0' }, to:{ opacity:'1' } },
          slideUp:  { from:{ opacity:'0', transform:'translateY(12px)' }, to:{ opacity:'1', transform:'translateY(0)' } },
          bounceIn: { from:{ opacity:'0', transform:'scale(.8)' }, to:{ opacity:'1', transform:'scale(1)' } },
        },
      },
    },
  }
</script>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700&display=swap" rel="stylesheet">
<style>
  body.body--dark {
    --bg-page:#080808; --bg-surface:#111; --bg-card:#161616;
    --bg-sidebar:#0e0e0e; --bg-header:#0a0a0a;
    --border:rgba(255,255,255,.07); --border-hover:rgba(255,255,255,.16);
    --text-1:#f0f0f0; --text-2:rgba(240,240,240,.52); --text-3:rgba(240,240,240,.26);
    --scrollbar:rgba(255,255,255,.12);
  }
  body.body--light {
    --bg-page:#f0f2f5; --bg-surface:#fff; --bg-card:#fff;
    --bg-sidebar:#fff; --bg-header:#fff;
    --border:rgba(0,0,0,.08); --border-hover:rgba(0,0,0,.20);
    --text-1:#0f0f0f; --text-2:rgba(15,15,15,.52); --text-3:rgba(15,15,15,.30);
    --scrollbar:rgba(0,0,0,.16);
  }
  * { box-sizing:border-box; }
  body { font-family:'Inter',sans-serif !important; }
  .nicegui-content { background:var(--bg-page) !important; min-height:100vh; }
  .q-card   { background:var(--bg-card)    !important; border-color:var(--border) !important; }
  .q-drawer { background:var(--bg-sidebar) !important; }
  .q-header { background:var(--bg-header)  !important; border-bottom:1px solid var(--border) !important; }
  .body--light .q-header { box-shadow:0 1px 4px rgba(0,0,0,.06) !important; }
  .body--light .q-field__control { background:#f8f9fa !important; }
  .body--light .q-field__label   { color:rgba(0,0,0,.45) !important; }
  .body--light .q-field__native,
  .body--light .q-field__input   { color:#111 !important; }
  .body--light .q-separator      { background:rgba(0,0,0,.08) !important; }
  ::-webkit-scrollbar { width:4px; }
  ::-webkit-scrollbar-track { background:transparent; }
  ::-webkit-scrollbar-thumb { background:var(--scrollbar); border-radius:4px; }
  .tf-text-1 { color:var(--text-1) !important; }
  .tf-text-2 { color:var(--text-2) !important; }
  .tf-text-3 { color:var(--text-3) !important; }
  .tf-card   { background:var(--bg-card) !important; border:1px solid var(--border) !important; }
  .tf-surface{ background:var(--bg-surface) !important; }
  .tf-border { border-color:var(--border) !important; }
  .tf-sidebar-active { background:rgba(59,130,246,.12) !important; color:#3b82f6 !important; }
  .body--light .tf-sidebar-active { background:rgba(59,130,246,.10) !important; }
  .tf-sidebar-row:hover { background:rgba(128,128,128,.08) !important; }
  .line-clamp-2 { display:-webkit-box; -webkit-line-clamp:2; -webkit-box-orient:vertical; overflow:hidden; }
  .tf-card-hover { transition:border-color .18s ease, box-shadow .18s ease, transform .18s ease; }
  .tf-card-hover:hover { border-color:var(--border-hover) !important; transform:translateY(-2px); box-shadow:0 6px 28px rgba(0,0,0,.22); }
  .body--light .tf-card-hover:hover { box-shadow:0 4px 16px rgba(0,0,0,.10); }
  .tf-icon-btn { transition:color .15s, background .15s, transform .15s !important; }
  .tf-icon-btn:hover  { transform:scale(1.13) !important; }
  .tf-icon-btn:active { transform:scale(.93)  !important; }
  .tf-stat-card { transition:transform .2s ease, box-shadow .2s ease; }
  .tf-stat-card:hover { transform:translateY(-3px); box-shadow:0 10px 28px rgba(0,0,0,.18); }
  .tf-link-pill { transition:background .15s, transform .15s; }
  .tf-link-pill:hover { background:rgba(59,130,246,.22) !important; transform:scale(1.04); }
  .q-notification { border-radius:12px !important; }
</style>
"""


@dataclass
class AppState:
    dark_mode:       bool = True
    filter_category: str  = "Todas"
    filter_status:   str  = "Todos"
    search_query:    str  = ""


class TaskDialog:
    def __init__(self, repo: TaskRepository, on_saved_callback):
        self.repo = repo
        self.on_saved = on_saved_callback
        self._editing_task: Optional[Task] = None
        self._link_rows: list[dict] = []
        self._dialog: Optional[ui.dialog] = None

    def open_create(self) -> None:
        self._editing_task = None
        self._link_rows = []
        self._build()

    def open_edit(self, task: Task) -> None:
        self._editing_task = task
        self._link_rows = []
        self._build()

    def _build(self) -> None:
        editing = self._editing_task is not None
        task = self._editing_task or Task(title="")

        with ui.dialog().props("persistent") as dlg, \
             ui.card().classes("w-[660px] max-w-[96vw] gap-0 p-0 overflow-hidden rounded-2xl animate-[slideUp_.3s_cubic-bezier(.16,1,.3,1)_both]"):
            self._dialog = dlg

            with ui.element("div").classes("flex items-center justify-between px-6 py-4 border-b border-[var(--border)]"):
                with ui.element("div").classes("flex items-center gap-3"):
                    ui.icon("edit" if editing else "add_task").classes("text-xl text-blue-400")
                    ui.label("Editar tarea" if editing else "Nueva tarea").classes("text-base font-semibold tf-text-1")
                ui.button(icon="close", on_click=dlg.close).props("flat round dense")

            with ui.column().classes("w-full gap-4 p-6"):
                title_input = ui.input("Título de la tarea *", value=task.title).classes("w-full").props("outlined dense")
                desc_input  = ui.textarea("Descripción", value=task.description).classes("w-full").props("outlined dense rows=2")
                with ui.row().classes("w-full gap-3"):
                    cat_input    = ui.input("Categoría", value=task.category).classes("flex-1").props("outlined dense")
                    prio_select  = ui.select(PRIORITIES, label="Prioridad", value=task.priority).classes("flex-1").props("outlined dense")
                    status_select= ui.select(STATUSES,   label="Estado",    value=task.status).classes("flex-1").props("outlined dense")

                ui.element("div").classes("w-full h-px bg-[var(--border)] my-1")
                with ui.element("div").classes("flex items-center justify-between"):
                    with ui.element("div").classes("flex items-center gap-2"):
                        ui.icon("link").classes("text-sm text-blue-400")
                        ui.label("Links de referencia").classes("text-sm font-medium tf-text-1")
                    ui.button(icon="add", on_click=lambda: self._add_link_row(links_container)).props("flat round dense color=primary")
                links_container = ui.column().classes("w-full gap-2")
                for lk in task.links:
                    self._add_link_row(links_container, lk.url, lk.label)

            with ui.element("div").classes("flex justify-end gap-2 px-6 py-4 border-t border-[var(--border)]"):
                ui.button("Cancelar", on_click=dlg.close).props("flat no-caps")
                ui.button("Guardar", icon="save",
                    on_click=lambda: self._save(dlg, task, title_input, desc_input, cat_input, prio_select, status_select),
                ).props("unelevated color=primary no-caps").classes("rounded-xl px-5")
        dlg.open()

    def _add_link_row(self, container: ui.column, url: str = "", label: str = "") -> None:
        row_data: dict = {}
        with container:
            with ui.row().classes("w-full gap-2 items-center animate-[fadeIn_.2s_ease_both]") as row_elem:
                url_ref   = ui.input("URL",      value=url).classes("flex-1").props("outlined dense")
                label_ref = ui.input("Etiqueta", value=label).classes("w-32").props("outlined dense")
                ui.button(icon="delete", on_click=lambda r=row_data: self._remove_link_row(r)).props("flat round dense color=negative").classes("tf-icon-btn")
                row_data.update(url_ref=url_ref, label_ref=label_ref, container=row_elem)
        self._link_rows.append(row_data)

    def _remove_link_row(self, row_data: dict) -> None:
        row_data["container"].delete()
        if row_data in self._link_rows:
            self._link_rows.remove(row_data)

    def _save(self, dlg, task, title_input, desc_input, cat_input, prio_select, status_select) -> None:
        title = title_input.value.strip()
        if not title:
            ui.notify("El título es obligatorio", type="negative", position="top")
            return
        # Comprensión de listas: recolectar links válidos
        links = [
            Link(url=r["url_ref"].value.strip(), label=r["label_ref"].value.strip())
            for r in self._link_rows if r["url_ref"].value.strip()
        ]
        task.title = title
        task.description = desc_input.value.strip()
        task.category = cat_input.value.strip() or "General"
        task.priority = prio_select.value
        task.status   = status_select.value
        task.links    = links
        if task.id:
            self.repo.update_task(task)
            ui.notify("✅  Tarea actualizada", type="positive", position="top")
        else:
            self.repo.create_task(task)
            ui.notify("✅  Tarea creada", type="positive", position="top")
        dlg.close()
        self.on_saved()


class TaskCard:
    def __init__(self, task: Task, repo: TaskRepository, on_change_callback, dialog: TaskDialog):
        self.task = task
        self.repo = repo
        self.on_change = on_change_callback
        self.dialog = dialog
        self._render()

    def _render(self) -> None:
        task = self.task
        p_bg, p_text, p_border = PRIORITY_COLORS.get(task.priority, ("","",""))
        p_bar                  = PRIORITY_BAR.get(task.priority, "bg-slate-500")
        s_bg, s_text           = STATUS_COLORS.get(task.status, ("",""))
        s_icon                 = STATUS_ICONS.get(task.status, "help")

        with ui.card().classes("w-full rounded-2xl p-0 overflow-hidden tf-card tf-card-hover").props("flat"):
            # Barra de prioridad
            ui.element("div").classes(f"w-full h-[3px] {p_bar}")

            with ui.element("div").classes("p-4 flex flex-col gap-3"):
                # Título + badge prioridad
                with ui.element("div").classes("flex items-start justify-between gap-2"):
                    with ui.element("div").classes("flex flex-col gap-1 flex-1 min-w-0"):
                        ui.label(task.title).classes("font-semibold text-[15px] leading-snug tf-text-1 truncate")
                        if task.description:
                            ui.label(task.description).classes("text-xs leading-relaxed line-clamp-2 tf-text-2")
                    with ui.element("span").classes(
                        f"shrink-0 text-[11px] font-medium px-2.5 py-0.5 rounded-full border "
                        f"cursor-default {p_bg} {p_text} {p_border} "
                        "transition-all duration-150 hover:opacity-80 hover:scale-105"
                    ):
                        ui.label(task.priority)

                # Estado + categoría + fecha
                with ui.element("div").classes("flex items-center gap-2 flex-wrap"):
                    with ui.element("div").classes(f"flex items-center gap-1 rounded-full px-2.5 py-1 {s_bg}"):
                        ui.icon(s_icon).classes(f"text-[14px] {s_text}")
                        ui.label(task.status).classes(f"text-[11px] font-medium {s_text}")
                    with ui.element("span").classes(
                        "text-[11px] px-2.5 py-0.5 rounded-full tf-text-2 "
                        "border border-[var(--border)] tf-surface"
                    ):
                        ui.label(task.category)
                    ui.label(task.created_at[:10]).classes("text-[11px] tf-text-3 ml-auto tabular-nums")

                # Links
                if task.links:
                    ui.element("div").classes("w-full h-px bg-[var(--border)]")
                    with ui.element("div").classes("flex items-center gap-1.5 flex-wrap"):
                        ui.icon("link").classes("text-[14px] tf-text-3")
                        for lk in task.links:
                            with ui.element("button").classes(
                                "tf-link-pill flex items-center gap-1 text-[11px] "
                                "text-blue-400 bg-blue-500/10 border border-blue-500/20 "
                                "rounded-lg px-2 py-0.5 cursor-pointer"
                            ).on("click", lambda url=lk.url: self._open_link(url)):
                                ui.icon("open_in_new").classes("text-[12px]")
                                ui.label(lk.display_label())

                # Acciones
                ui.element("div").classes("w-full h-px bg-[var(--border)]")
                with ui.element("div").classes("flex items-center gap-0.5"):
                    ui.button(icon=s_icon, on_click=self._cycle_status).props("flat round dense").classes(f"tf-icon-btn {s_text}").tooltip("Cambiar estado")
                    ui.button(icon="open_in_browser", on_click=self._open_all_links).props("flat round dense color=primary").classes("tf-icon-btn").tooltip("Abrir todos los links")
                    ui.element("div").classes("flex-1")
                    ui.button(icon="edit",           on_click=lambda: self.dialog.open_edit(task)).props("flat round dense").classes("tf-icon-btn tf-text-2").tooltip("Editar")
                    ui.button(icon="delete_outline", on_click=self._confirm_delete).props("flat round dense color=negative").classes("tf-icon-btn").tooltip("Eliminar")

    @staticmethod
    def _normalize_url(url: str) -> str:
        return url if url.startswith(("http://", "https://")) else "https://" + url

    def _open_link(self, url: str) -> None:
        url = self._normalize_url(url)
        ui.run_javascript(f"window.open({url!r},'_blank','width=1280,height=800,noopener,noreferrer')")

    def _open_all_links(self) -> None:
        if not self.task.links:
            ui.notify("Esta tarea no tiene links", type="warning", position="top")
            return
        launcher = f"http://localhost:8080/links/{self.task.id}"
        ui.run_javascript(f"window.open({launcher!r},'_blank','width=720,height=520,left=200,top=150,resizable=yes,scrollbars=yes')")
        ui.notify(f"🔗 Abriendo {len(self.task.links)} link(s)", type="positive", position="top")

    def _cycle_status(self) -> None:
        idx = STATUSES.index(self.task.status)
        new_status = STATUSES[(idx + 1) % len(STATUSES)]
        self.repo.update_status(self.task.id, new_status)
        ui.notify(f"Estado → {new_status}", type="info", position="top")
        self.on_change()

    def _confirm_delete(self) -> None:
        with ui.dialog() as confirm_dlg, \
             ui.card().classes("p-0 overflow-hidden rounded-2xl w-80 animate-[bounceIn_.35s_cubic-bezier(.34,1.56,.64,1)_both]"):
            with ui.element("div").classes("p-6 flex flex-col gap-3"):
                with ui.element("div").classes("flex items-center gap-3"):
                    with ui.element("div").classes("w-10 h-10 rounded-full bg-red-500/15 flex items-center justify-center shrink-0"):
                        ui.icon("delete_forever").classes("text-red-400")
                    with ui.element("div"):
                        ui.label("¿Eliminar tarea?").classes("text-[15px] font-semibold tf-text-1")
                        ui.label(self.task.title).classes("text-xs tf-text-2 truncate max-w-[180px]")
                ui.label("Esta acción es permanente y no se puede deshacer.").classes("text-xs text-red-400/80")
            with ui.element("div").classes("flex justify-end gap-2 px-6 py-4 border-t border-[var(--border)]"):
                ui.button("Cancelar", on_click=confirm_dlg.close).props("flat no-caps")
                ui.button("Eliminar", icon="delete", on_click=lambda: self._do_delete(confirm_dlg)).props("color=negative unelevated no-caps").classes("rounded-xl px-4")
        confirm_dlg.open()

    def _do_delete(self, dlg: ui.dialog) -> None:
        self.repo.delete_task(self.task.id)
        ui.notify("🗑️  Tarea eliminada", type="negative", position="top")
        dlg.close()
        self.on_change()


class MainApp:
    def __init__(self):
        try:
            self.repo = TaskRepository()
            log.debug("TaskRepository inicializado — DB: %s", self.repo.db_path)
        except Exception as e:
            log.critical("❌ Error inicializando TaskRepository: %s", e, exc_info=True)
            raise
        self.state            = AppState()
        self.dialog           = TaskDialog(self.repo, self._refresh)
        self._cards_container: Optional[ui.element] = None
        self._sidebar_container: Optional[ui.element] = None
        self._dark            = None
        self._drawer          = None

    def build(self) -> None:
        try:
            self._dark = ui.dark_mode(value=self.state.dark_mode)
            ui.add_head_html(TW_HEAD)
            log.debug("UI: dark_mode=%s", self.state.dark_mode)

            with ui.header().classes("items-center justify-between px-5 py-2.5 h-14"):
                self._build_header()

            with ui.left_drawer(value=True).classes("pt-5 px-0") as self._drawer:
                self._build_sidebar()

            with ui.column().classes("w-full gap-5 p-5 max-w-6xl mx-auto"):
                self._build_stats()
                self._build_filters()
                self._cards_container = ui.column().classes("w-full gap-3")
                self._render_cards()

            log.info("✅ UI construida correctamente")
        except Exception as e:
            log.critical("❌ Error construyendo UI: %s", e, exc_info=True)
            raise

    def _build_header(self) -> None:
        with ui.element("div").classes("flex items-center gap-2.5"):
            ui.button(icon="menu", on_click=self._toggle_sidebar).props("flat round dense").classes("tf-icon-btn tf-text-2").tooltip("Panel")
            with ui.element("div").classes("flex items-center gap-2"):
                ui.icon("task_alt").classes("text-[22px] text-blue-400")
                ui.label("TaskFlow").classes("text-[18px] font-bold tracking-tight tf-text-1")

        with ui.element("div").classes("flex items-center gap-2"):
            ui.button(text="Nueva tarea", icon="add", on_click=self.dialog.open_create).props("unelevated color=primary no-caps").classes(
                "rounded-xl px-4 text-[13px] font-medium transition-transform hover:scale-[1.03] active:scale-95"
            )
            theme_icon = "light_mode" if self.state.dark_mode else "dark_mode"
            tip = "Modo claro" if self.state.dark_mode else "Modo oscuro"
            ui.button(icon=theme_icon, on_click=self._toggle_dark).props("flat round").classes("tf-icon-btn tf-text-2").tooltip(tip)

    def _build_sidebar(self) -> None:
        def section_label(text: str) -> None:
            ui.label(text).classes(
                "text-[10px] font-bold tf-text-3 px-4 tracking-[.1em] uppercase mt-2 mb-1"
            )

        # ── Estado ────────────────────────────────────────────────
        section_label("Estado")

        # Definir callbacks FUERA del loop para evitar problemas de scope
        def make_status_cb(o: str):
            def cb():
                self.state.filter_status = o
                self._refresh()
            return cb

        for opt in ["Todos"] + STATUSES:
            is_active = self.state.filter_status == opt
            _, s_text = STATUS_COLORS.get(opt, ("", ""))
            icon      = STATUS_ICONS.get(opt, "filter_list")
            row_cls   = (
                "tf-sidebar-row flex items-center gap-2.5 px-4 py-2 mx-2 "
                "rounded-xl cursor-pointer transition-all duration-150 "
                + ("tf-sidebar-active" if is_active else "")
            )
            with ui.element("div").classes(row_cls).on("click", make_status_cb(opt)):
                ui.icon(icon).classes(
                    f"text-[16px] transition-colors "
                    f"{'text-blue-400' if is_active else (s_text or 'tf-text-3')}"
                )
                ui.label(opt).classes(
                    f"text-[13px] "
                    f"font-{'medium' if is_active else 'normal'} "
                    f"{'text-blue-400' if is_active else 'tf-text-2'}"
                )

        # ── Categoría ─────────────────────────────────────────────
        ui.element("div").classes("h-px bg-[var(--border)] mx-4 my-3")
        section_label("Categoría")

        # Callback definido ANTES del loop — patrón closure seguro
        def make_cat_cb(c: str):
            def cb():
                self.state.filter_category = c
                self._refresh()
            return cb

        for cat in ["Todas"] + self.repo.get_categories():
            is_active = self.state.filter_category == cat
            row_cls   = (
                "tf-sidebar-row flex items-center gap-2.5 px-4 py-2 mx-2 "
                "rounded-xl cursor-pointer transition-all duration-150 "
                + ("tf-sidebar-active" if is_active else "")
            )
            with ui.element("div").classes(row_cls).on("click", make_cat_cb(cat)):
                ui.icon("folder_open" if is_active else "folder").classes(
                    f"text-[16px] {'text-blue-400' if is_active else 'tf-text-3'}"
                )
                ui.label(cat).classes(
                    f"text-[13px] "
                    f"font-{'medium' if is_active else 'normal'} "
                    f"{'text-blue-400' if is_active else 'tf-text-2'}"
                )

        # ── Resumen ───────────────────────────────────────────────
        # FIX: usar ui.row() con w-full para que justify-between funcione
        # correctamente dentro del drawer de NiceGUI/Quasar
        ui.element("div").classes("h-px bg-[var(--border)] mx-4 my-3")
        section_label("Resumen")
        stats = self.repo.get_stats()
        for label, val, color in [
            ("Total",       stats["total"],    "tf-text-1"),
            ("Pendientes",  stats["pendiente"],"text-amber-400"),
            ("En progreso", stats["progreso"], "text-blue-400"),
            ("Completadas", stats["completas"],"text-emerald-400"),
        ]:
            with ui.row().classes("w-full items-center justify-between px-4 py-1"):
                ui.label(label).classes("text-[12px] tf-text-2")
                ui.label(str(val)).classes(f"text-[13px] font-bold tabular-nums {color}")

    def _build_stats(self) -> None:
        stats = self.repo.get_stats()
        defs = [
            ("task_alt",    "Total",       stats["total"],    "text-white",        "bg-white/5",        "border-white/10"),
            ("pending",     "En progreso", stats["progreso"], "text-blue-400",     "bg-blue-500/[.08]", "border-blue-500/15"),
            ("check_circle","Completadas", stats["completas"],"text-emerald-400",  "bg-emerald-500/[.08]","border-emerald-500/15"),
            ("schedule",    "Pendientes",  stats["pendiente"],"text-amber-400",    "bg-amber-500/[.08]","border-amber-500/15"),
        ]
        with ui.grid(columns=4).classes("w-full gap-3"):
            for icon, label, val, color, bg, border in defs:
                with ui.element("div").classes(f"tf-stat-card rounded-2xl border {border} {bg} p-4 animate-[fadeIn_.3s_ease_both] cursor-default"):
                    with ui.element("div").classes("flex items-center gap-2 mb-2"):
                        with ui.element("div").classes(f"w-7 h-7 rounded-lg {bg} border {border} flex items-center justify-center"):
                            ui.icon(icon).classes(f"text-[16px] {color}")
                        ui.label(label).classes("text-[11px] tf-text-2 font-medium")
                    ui.label(str(val)).classes(f"text-[32px] font-bold leading-none {color} tabular-nums animate-[bounceIn_.4s_cubic-bezier(.34,1.56,.64,1)_both]")

    def _build_filters(self) -> None:
        with ui.row().classes("w-full items-center gap-3"):
            ui.input(placeholder="🔍  Buscar tareas...", on_change=self._on_search).classes("flex-1").props("outlined dense clearable")
            ui.select(["Más recientes", "Prioridad", "Título"], label="Ordenar", value="Más recientes").classes("w-40").props("outlined dense")

    def _on_search(self, e) -> None:
        self.state.search_query = e.value or ""
        self._render_cards()

    def _render_cards(self) -> None:
        if self._cards_container is None:
            return
        self._cards_container.clear()
        try:
            tasks = self.repo.get_all_tasks(
                category=self.state.filter_category,
                status=self.state.filter_status,
            )
            log.debug(
                "_render_cards: %d tarea(s) | cat=%s | status=%s",
                len(tasks), self.state.filter_category, self.state.filter_status,
            )
        except Exception as e:
            log.error("❌ Error cargando tareas: %s", e, exc_info=True)
            with self._cards_container:
                ui.label(f"Error cargando tareas: {e}").classes("text-red-400 p-4")
            return

        # Comprensión de listas: filtro de búsqueda
        query = self.state.search_query.lower()
        if query:
            tasks = [t for t in tasks if query in t.title.lower() or query in t.description.lower()]

        with self._cards_container:
            if not tasks:
                with ui.element("div").classes("w-full flex flex-col items-center py-20 gap-3 animate-[fadeIn_.4s_ease_both]"):
                    with ui.element("div").classes("w-16 h-16 rounded-2xl bg-white/5 border border-[var(--border)] flex items-center justify-center mb-2"):
                        ui.icon("inbox").classes("text-4xl tf-text-3")
                    ui.label("Sin tareas").classes("text-[16px] font-semibold tf-text-2")
                    ui.label("Crea tu primera tarea con el botón + Nueva tarea").classes("text-[13px] tf-text-3")
            else:
                with ui.grid(columns=2).classes("w-full gap-3"):
                    # Animación en cascada con comprensión de listas para delay dinámico
                    delays = [f"{i * 0.06:.2f}s" for i in range(len(tasks))]
                    for task, delay in zip(tasks, delays):
                        with ui.element("div").classes(f"animate-[slideUp_.3s_cubic-bezier(.16,1,.3,1)_{delay}_both]"):
                            TaskCard(task, self.repo, self._refresh, self.dialog)

    def _refresh(self) -> None:
        """
        Refresh in-place: re-renderiza sidebar y tarjetas SIN recargar
        la página, preservando el AppState (filtros, dark_mode, etc.).
        ui.navigate.reload() destruía el AppState en cada click.
        """
        log.debug(
            "_refresh() in-place | cat=%s | status=%s",
            self.state.filter_category, self.state.filter_status,
        )
        # Re-renderizar sidebar (actualiza ítem activo)
        if self._sidebar_container:
            self._sidebar_container.clear()
            with self._sidebar_container:
                self._build_sidebar()
        # Re-renderizar tarjetas
        self._render_cards()

    def _toggle_sidebar(self) -> None:
        if self._drawer:
            self._drawer.toggle()

    def _toggle_dark(self) -> None:
        self.state.dark_mode = not self.state.dark_mode
        self._dark.set_value(self.state.dark_mode)
        mode = "dark" if self.state.dark_mode else "light"
        ui.run_javascript(f"localStorage.setItem('tf_theme','{mode}')")


@ui.page("/links/{task_id}")
def links_window(task_id: int) -> None:
    repo     = TaskRepository()
    tasks    = repo.get_all_tasks()
    matching = [t for t in tasks if t.id == task_id]

    ui.dark_mode(value=True)
    ui.add_head_html(TW_HEAD)

    with ui.element("div").classes("w-full max-w-lg mx-auto p-6 flex flex-col gap-4 animate-[slideUp_.3s_cubic-bezier(.16,1,.3,1)_both]"):
        if not matching:
            with ui.element("div").classes("flex flex-col items-center py-16 gap-3"):
                ui.icon("error_outline").classes("text-5xl text-red-400")
                ui.label("Tarea no encontrada").classes("text-lg font-semibold tf-text-1")
                ui.label(f"No existe una tarea con id={task_id}").classes("text-sm tf-text-2")
            return

        task = matching[0]

        with ui.element("div").classes("flex items-center gap-3"):
            with ui.element("div").classes("w-10 h-10 rounded-xl bg-blue-500/15 border border-blue-500/20 flex items-center justify-center shrink-0"):
                ui.icon("task_alt").classes("text-xl text-blue-400")
            with ui.element("div").classes("flex flex-col"):
                ui.label(task.title).classes("text-[16px] font-bold leading-tight tf-text-1")
                ui.label(f"{len(task.links)} link(s)  ·  {task.category}").classes("text-[11px] tf-text-3")

        ui.element("div").classes("h-px bg-[var(--border)]")

        if not task.links:
            with ui.element("div").classes("flex flex-col items-center py-10 gap-2"):
                ui.icon("link_off").classes("text-4xl tf-text-3")
                ui.label("Esta tarea no tiene links registrados").classes("text-sm tf-text-2")
            return

        for lk in task.links:
            url   = lk.url if lk.url.startswith(("http://", "https://")) else "https://" + lk.url
            label = lk.label if lk.label else lk.url

            with ui.element("div").classes("tf-card tf-card-hover rounded-xl overflow-hidden animate-[slideUp_.25s_ease_both]"):
                with ui.element("div").classes("flex items-center gap-3 px-4 py-3"):
                    with ui.element("div").classes("w-8 h-8 rounded-lg bg-blue-500/10 border border-blue-500/20 flex items-center justify-center shrink-0"):
                        ui.icon("open_in_new").classes("text-[15px] text-blue-400")
                    with ui.element("div").classes("flex flex-col flex-1 min-w-0"):
                        ui.label(label).classes("text-[13px] font-medium tf-text-1 leading-snug")
                        ui.label(url).classes("text-[11px] tf-text-3 truncate")
                    ui.button("Abrir",
                        on_click=lambda u=url: ui.run_javascript(f"window.open({u!r},'_blank','noopener,noreferrer')")
                    ).props("unelevated color=primary no-caps dense").classes("shrink-0 rounded-lg px-3 text-[12px] transition-transform hover:scale-[1.04] active:scale-95")

        if len(task.links) > 1:
            ui.element("div").classes("h-px bg-[var(--border)]")

            def open_all_from_launcher() -> None:
                # Comprensión de listas: normalizar todas las URLs
                urls = [lk.url if lk.url.startswith(("http://","https://")) else "https://"+lk.url for lk in task.links]
                js = "\n".join(f"window.open({u!r},'_blank','noopener,noreferrer');" for u in urls)
                ui.run_javascript(js)
                ui.notify("✅ Todos los links abiertos", type="positive", position="top")

            ui.button(f"Abrir los {len(task.links)} links a la vez", icon="open_in_browser", on_click=open_all_from_launcher).props("unelevated color=primary no-caps").classes("w-full rounded-xl transition-transform hover:scale-[1.02] active:scale-[.98]")


@ui.page("/")
def index():
    try:
        log.debug("Petición a /  — construyendo página")
        main_app = MainApp()
        main_app.build()
    except Exception as e:
        log.error("❌ Error en index(): %s", e, exc_info=True)
        ui.label(f"Error iniciando la app: {e}").classes("text-red-400 p-8 text-lg")


if __name__ in {"__main__", "__mp_main__"}:
    log.info("Iniciando ui.run() en puerto 8080")
    try:
        ui.run(title="TaskFlow", dark=True, port=8080, favicon="✅", reload=False)
    except KeyboardInterrupt:
        log.info("TaskFlow detenido por el usuario (Ctrl+C)")
    except Exception as e:
        log.critical("❌ Error fatal en ui.run(): %s", e, exc_info=True)
        sys.exit(1)