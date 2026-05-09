"""
database.py — Capa de persistencia SQLite
Patrón: Repository con dataclasses pythónicas
"""

import sqlite3
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Optional

DB_PATH = Path(__file__).parent / "tasks.db"


@dataclass
class Link:
    """Representa un enlace asociado a una tarea."""
    url: str
    label: str = ""
    id: Optional[int] = None

    def display_label(self) -> str:
        return self.label if self.label else self.url


@dataclass
class Task:
    """Representa una tarea con sus metadatos y enlaces."""
    title: str
    description: str = ""
    category: str = "General"
    priority: str = "Media"   # Alta | Media | Baja
    status: str = "Pendiente" # Pendiente | En progreso | Completada
    created_at: str = field(default_factory=lambda: datetime.now().isoformat(timespec="seconds"))
    id: Optional[int] = None
    links: list[Link] = field(default_factory=list)

    @property
    def priority_color(self) -> str:
        return {"Alta": "negative", "Media": "warning", "Baja": "positive"}.get(self.priority, "grey")

    @property
    def status_icon(self) -> str:
        return {
            "Pendiente": "radio_button_unchecked",
            "En progreso": "pending",
            "Completada": "check_circle",
        }.get(self.status, "help")


class TaskRepository:
    """
    Repositorio SQLite para Tasks y Links.
    Maneja conexiones de forma segura con context managers.
    """

    def __init__(self, db_path: Path = DB_PATH):
        self.db_path = db_path
        self._init_schema()

    # ── Conexión ──────────────────────────────────────────────────
    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row  # acceso por nombre de columna
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    # ── Esquema ───────────────────────────────────────────────────
    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript("""
                CREATE TABLE IF NOT EXISTS tasks (
                    id          INTEGER PRIMARY KEY AUTOINCREMENT,
                    title       TEXT    NOT NULL,
                    description TEXT    DEFAULT '',
                    category    TEXT    DEFAULT 'General',
                    priority    TEXT    DEFAULT 'Media',
                    status      TEXT    DEFAULT 'Pendiente',
                    created_at  TEXT    NOT NULL
                );

                CREATE TABLE IF NOT EXISTS links (
                    id       INTEGER PRIMARY KEY AUTOINCREMENT,
                    task_id  INTEGER NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
                    url      TEXT    NOT NULL,
                    label    TEXT    DEFAULT ''
                );
            """)

    # ── CRUD Tasks ────────────────────────────────────────────────
    def create_task(self, task: Task) -> Task:
        with self._connect() as conn:
            cursor = conn.execute(
                """INSERT INTO tasks (title, description, category, priority, status, created_at)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (task.title, task.description, task.category,
                 task.priority, task.status, task.created_at),
            )
            task.id = cursor.lastrowid
            # Insertar links en lote con comprensión
            if task.links:
                conn.executemany(
                    "INSERT INTO links (task_id, url, label) VALUES (?, ?, ?)",
                    [(task.id, lk.url, lk.label) for lk in task.links],
                )
        return task

    def update_task(self, task: Task) -> None:
        with self._connect() as conn:
            conn.execute(
                """UPDATE tasks
                   SET title=?, description=?, category=?, priority=?, status=?
                   WHERE id=?""",
                (task.title, task.description, task.category,
                 task.priority, task.status, task.id),
            )
            # Reemplazar links: borrar los viejos, insertar los nuevos
            conn.execute("DELETE FROM links WHERE task_id=?", (task.id,))
            if task.links:
                conn.executemany(
                    "INSERT INTO links (task_id, url, label) VALUES (?, ?, ?)",
                    [(task.id, lk.url, lk.label) for lk in task.links],
                )

    def delete_task(self, task_id: int) -> None:
        with self._connect() as conn:
            conn.execute("DELETE FROM tasks WHERE id=?", (task_id,))

    def update_status(self, task_id: int, status: str) -> None:
        with self._connect() as conn:
            conn.execute("UPDATE tasks SET status=? WHERE id=?", (status, task_id))

    # ── Consultas ─────────────────────────────────────────────────
    def get_all_tasks(self, category: Optional[str] = None, status: Optional[str] = None) -> list[Task]:
        query = "SELECT * FROM tasks"
        params: list = []
        filters = []

        if category and category != "Todas":
            filters.append("category=?")
            params.append(category)
        if status and status != "Todos":
            filters.append("status=?")
            params.append(status)
        if filters:
            query += " WHERE " + " AND ".join(filters)
        query += " ORDER BY created_at DESC"

        with self._connect() as conn:
            rows = conn.execute(query, params).fetchall()
            tasks = [self._row_to_task(row) for row in rows]
            # Cargar links en batch con comprensión
            task_ids = [t.id for t in tasks]
            if task_ids:
                placeholders = ",".join("?" * len(task_ids))
                link_rows = conn.execute(
                    f"SELECT * FROM links WHERE task_id IN ({placeholders})", task_ids
                ).fetchall()
                links_by_task: dict[int, list[Link]] = {}
                for lr in link_rows:
                    links_by_task.setdefault(lr["task_id"], []).append(
                        Link(url=lr["url"], label=lr["label"], id=lr["id"])
                    )
                for task in tasks:
                    task.links = links_by_task.get(task.id, [])
        return tasks

    def get_categories(self) -> list[str]:
        with self._connect() as conn:
            rows = conn.execute("SELECT DISTINCT category FROM tasks ORDER BY category").fetchall()
            return [r["category"] for r in rows]

    def get_stats(self) -> dict:
        with self._connect() as conn:
            total     = conn.execute("SELECT COUNT(*) FROM tasks").fetchone()[0]
            pendiente = conn.execute("SELECT COUNT(*) FROM tasks WHERE status='Pendiente'").fetchone()[0]
            progreso  = conn.execute("SELECT COUNT(*) FROM tasks WHERE status='En progreso'").fetchone()[0]
            completas = conn.execute("SELECT COUNT(*) FROM tasks WHERE status='Completada'").fetchone()[0]
        return {
            "total": total,
            "pendiente": pendiente,
            "progreso": progreso,
            "completas": completas,
        }

    # ── Helper ────────────────────────────────────────────────────
    @staticmethod
    def _row_to_task(row: sqlite3.Row) -> Task:
        return Task(
            id=row["id"],
            title=row["title"],
            description=row["description"],
            category=row["category"],
            priority=row["priority"],
            status=row["status"],
            created_at=row["created_at"],
        )