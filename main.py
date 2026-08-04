import os
import sqlite3
from typing import Optional
from dotenv import load_dotenv
from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse

load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///tasks.db")
REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")

HAS_PSYCOPG2 = False
try:
    import psycopg2
    from psycopg2.extras import RealDictCursor
    HAS_PSYCOPG2 = True
except ImportError:
    HAS_PSYCOPG2 = False


def check_postgres():
    if HAS_PSYCOPG2 and (DATABASE_URL.startswith("postgresql://") or DATABASE_URL.startswith("postgres://")):
        try:
            conn = psycopg2.connect(DATABASE_URL, cursor_factory=RealDictCursor, connect_timeout=1)
            conn.close()
            return True
        except Exception:
            return False
    return False


POSTGRES_ACTIVE = check_postgres()


def get_db():
    if POSTGRES_ACTIVE:
        conn = psycopg2.connect(DATABASE_URL, cursor_factory=RealDictCursor)
        return conn, "postgres"
    else:
        conn = sqlite3.connect("tasks.db")
        conn.row_factory = sqlite3.Row
        return conn, "sqlite"


def init_db():
    conn, engine = get_db()
    cursor = conn.cursor()

    if engine == "postgres":
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS tasks (
                id SERIAL PRIMARY KEY,
                title VARCHAR(255) NOT NULL,
                done BOOLEAN NOT NULL DEFAULT FALSE
            )
        """)
        conn.commit()

        cursor.execute("SELECT COUNT(*) as count FROM tasks")
        count = cursor.fetchone()["count"]
        if count == 0:
            cursor.executemany(
                "INSERT INTO tasks (title, done) VALUES (%s, %s)",
                [
                    ("Buy groceries", False),
                    ("Read a book", True),
                    ("Clean the room", False),
                ]
            )
            conn.commit()
    else:
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS tasks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                done BOOLEAN NOT NULL DEFAULT 0
            )
        """)
        conn.commit()

        cursor.execute("SELECT COUNT(*) as count FROM tasks")
        count = cursor.fetchone()["count"]
        if count == 0:
            cursor.executemany(
                "INSERT INTO tasks (title, done) VALUES (?, ?)",
                [
                    ("Buy groceries", False),
                    ("Read a book", True),
                    ("Clean the room", False),
                ]
            )
            conn.commit()

    conn.close()


init_db()

app = FastAPI(
    title="Task API",
    version="1.0",
    description="Containerized To-Do List CRUD API backed by PostgreSQL, SQLite fallback, and Docker"
)


@app.get("/", summary="API Root")
def get_root():
    _, engine = get_db()
    return {
        "name": "Task API",
        "version": "1.0",
        "database": engine,
        "endpoints": ["/tasks", "/health", "/stats"]
    }


@app.get("/health", summary="Health Check")
def get_health():
    _, engine = get_db()
    redis_status = "disabled"
    try:
        import redis
        r = redis.from_url(REDIS_URL, socket_connect_timeout=1)
        if r.ping():
            redis_status = "connected"
    except Exception:
        redis_status = "disconnected"

    return {
        "status": "ok",
        "database": engine,
        "redis": redis_status
    }


@app.get("/tasks", summary="List Tasks")
def get_tasks(done: Optional[bool] = None, search: Optional[str] = None):
    conn, engine = get_db()
    cursor = conn.cursor()

    placeholder = "%s" if engine == "postgres" else "?"
    query = "SELECT id, title, done FROM tasks"
    params = []
    conditions = []

    if done is not None:
        conditions.append(f"done = {placeholder}")
        params.append(done if engine == "postgres" else (1 if done else 0))

    if search:
        conditions.append(f"LOWER(title) LIKE {placeholder}")
        params.append(f"%{search.lower().strip()}%")

    if conditions:
        query += " WHERE " + " AND ".join(conditions)

    query += " ORDER BY id ASC"

    cursor.execute(query, params)
    rows = cursor.fetchall()
    conn.close()

    result = []
    for r in rows:
        result.append({
            "id": r["id"],
            "title": r["title"],
            "done": bool(r["done"])
        })
    return result


@app.get("/tasks/{task_id}", summary="Get Task by ID")
def get_task(task_id: int):
    conn, engine = get_db()
    cursor = conn.cursor()
    placeholder = "%s" if engine == "postgres" else "?"
    cursor.execute(f"SELECT id, title, done FROM tasks WHERE id = {placeholder}", (task_id,))
    row = cursor.fetchone()
    conn.close()

    if not row:
        return JSONResponse(
            status_code=404,
            content={"error": f"Task {task_id} not found"}
        )

    return {
        "id": row["id"],
        "title": row["title"],
        "done": bool(row["done"])
    }


@app.post("/tasks", status_code=201, summary="Create Task")
async def create_task(request: Request):
    try:
        body = await request.json()
    except Exception:
        body = {}

    title = body.get("title")
    if not isinstance(title, str) or not title.strip():
        return JSONResponse(
            status_code=400,
            content={"error": "Title is required and cannot be empty"}
        )

    clean_title = title.strip()
    conn, engine = get_db()
    cursor = conn.cursor()

    if engine == "postgres":
        cursor.execute(
            "INSERT INTO tasks (title, done) VALUES (%s, FALSE) RETURNING id",
            (clean_title,)
        )
        new_id = cursor.fetchone()["id"]
        conn.commit()
    else:
        cursor.execute(
            "INSERT INTO tasks (title, done) VALUES (?, 0)",
            (clean_title,)
        )
        conn.commit()
        new_id = cursor.lastrowid

    conn.close()

    new_task = {
        "id": new_id,
        "title": clean_title,
        "done": False
    }
    return JSONResponse(status_code=201, content=new_task)


@app.put("/tasks/{task_id}", summary="Update Task")
async def update_task(task_id: int, request: Request):
    conn, engine = get_db()
    cursor = conn.cursor()
    placeholder = "%s" if engine == "postgres" else "?"

    cursor.execute(f"SELECT id, title, done FROM tasks WHERE id = {placeholder}", (task_id,))
    row = cursor.fetchone()

    if not row:
        conn.close()
        return JSONResponse(
            status_code=404,
            content={"error": f"Task {task_id} not found"}
        )

    try:
        body = await request.json()
    except Exception:
        body = {}

    if not body or not isinstance(body, dict):
        conn.close()
        return JSONResponse(
            status_code=400,
            content={"error": "Request body cannot be empty"}
        )

    title = body.get("title")
    done = body.get("done")

    if title is None and done is None:
        conn.close()
        return JSONResponse(
            status_code=400,
            content={"error": "Must provide 'title' or 'done' to update"}
        )

    new_title = row["title"]
    if title is not None:
        if not isinstance(title, str) or not title.strip():
            conn.close()
            return JSONResponse(
                status_code=400,
                content={"error": "Title cannot be empty"}
            )
        new_title = title.strip()

    new_done = bool(row["done"])
    if done is not None:
        if not isinstance(done, bool):
            conn.close()
            return JSONResponse(
                status_code=400,
                content={"error": "Field 'done' must be a boolean"}
            )
        new_done = done

    if engine == "postgres":
        cursor.execute(
            "UPDATE tasks SET title = %s, done = %s WHERE id = %s",
            (new_title, new_done, task_id)
        )
    else:
        cursor.execute(
            "UPDATE tasks SET title = ?, done = ? WHERE id = ?",
            (new_title, 1 if new_done else 0, task_id)
        )

    conn.commit()
    conn.close()

    return {
        "id": task_id,
        "title": new_title,
        "done": new_done
    }


@app.delete("/tasks/{task_id}", summary="Delete Task")
def delete_task(task_id: int):
    conn, engine = get_db()
    cursor = conn.cursor()
    placeholder = "%s" if engine == "postgres" else "?"

    cursor.execute(f"SELECT id FROM tasks WHERE id = {placeholder}", (task_id,))
    row = cursor.fetchone()

    if not row:
        conn.close()
        return JSONResponse(
            status_code=404,
            content={"error": f"Task {task_id} not found"}
        )

    cursor.execute(f"DELETE FROM tasks WHERE id = {placeholder}", (task_id,))
    conn.commit()
    conn.close()

    return Response(status_code=204)


@app.get("/stats", summary="Task Statistics")
def get_stats():
    conn, engine = get_db()
    cursor = conn.cursor()

    if engine == "postgres":
        cursor.execute("""
            SELECT
                COUNT(*) as total,
                COUNT(CASE WHEN done = TRUE THEN 1 END) as done_count
            FROM tasks
        """)
    else:
        cursor.execute("""
            SELECT
                COUNT(*) as total,
                COUNT(CASE WHEN done = 1 THEN 1 END) as done_count
            FROM tasks
        """)

    row = cursor.fetchone()
    conn.close()

    total = row["total"]
    done_cnt = row["done_count"]
    open_cnt = total - done_cnt
    return {
        "total": total,
        "done": done_cnt,
        "open": open_cnt
    }


@app.post("/reset", summary="Reset Tasks")
def reset_tasks():
    conn, engine = get_db()
    cursor = conn.cursor()

    if engine == "postgres":
        cursor.execute("TRUNCATE TABLE tasks RESTART IDENTITY")
        cursor.executemany(
            "INSERT INTO tasks (title, done) VALUES (%s, %s)",
            [
                ("Buy groceries", False),
                ("Read a book", True),
                ("Clean the room", False),
            ]
        )
        conn.commit()
        cursor.execute("SELECT id, title, done FROM tasks ORDER BY id ASC")
    else:
        cursor.execute("DELETE FROM tasks")
        try:
            cursor.execute("DELETE FROM sqlite_sequence WHERE name='tasks'")
        except Exception:
            pass

        cursor.executemany(
            "INSERT INTO tasks (title, done) VALUES (?, ?)",
            [
                ("Buy groceries", False),
                ("Read a book", True),
                ("Clean the room", False),
            ]
        )
        conn.commit()
        cursor.execute("SELECT id, title, done FROM tasks ORDER BY id ASC")

    rows = cursor.fetchall()
    conn.close()

    result = [{"id": r["id"], "title": r["title"], "done": bool(r["done"])} for r in rows]
    return {"message": "Tasks reset to initial state", "tasks": result}
