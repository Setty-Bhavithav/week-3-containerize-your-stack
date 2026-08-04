# Task API — Containerized Full-Stack Service (FastAPI + PostgreSQL + Docker Compose)

A production-grade, containerized REST API built with **Python 3.11** and **FastAPI**, backed by **PostgreSQL 15** with persistent volume storage, environment variable configuration (`.env`), database initialization (`init.sql`), and an optional **Redis 7** cache container as part of Week 3 Assignment 3 (`BE-04`).

---

## 🏛️ Clean Architecture & Layering

> **Architecture Verification:**  
> Swapping the storage layer from in-memory arrays to SQLite, and now to **PostgreSQL in Docker**, required modifying **zero REST routes or service signatures**. Clients continue sending identical HTTP requests to `/tasks`, receiving identical JSON responses and status codes (`200`, `201`, `204`, `400`, `404`).

```text
[ Client (curl / Swagger UI) ]
             │
             ▼
   [ FastAPI REST Routes ]  (Unchanged across all assignments)
             │
             ▼
   [ Repository Layer ]     (Reads DATABASE_URL from .env)
             │
             ▼
 [ PostgreSQL (Docker Volume) ] + [ Redis Container ]
```

---

## 🐳 Docker Stack Architecture

The entire stack is orchestrated using `docker-compose.yml`:

1. **`app` Service:** FastAPI service running on Python 3.11 slim image (exposes port `8000`).
2. **`db` Service:** `postgres:15-alpine` database container with persistent volume storage (`postgres_data`) and automatic initialization (`init.sql`).
3. **`redis` Service (Stretch Goal):** `redis:7-alpine` container pinged during health checks.

---

## 🚀 How to Run the Stack

### 1. Environment Configuration
Clone the repository and set up environment variables:
```bash
git clone https://github.com/Setty-Bhavithav/week-3-containerize-your-stack.git
cd week-3-containerize-your-stack

cp .env.example .env
```

`README.md` and repository include `.env.example` committed to Git, while `.env` is gitignored to protect secrets.

### 2. Start the Entire Stack (One Command)
```bash
docker compose up --build -d
```
This builds the application container and starts PostgreSQL, Redis, and FastAPI in sync.

Access points:
- **API Base:** `http://localhost:8000`
- **Swagger Documentation:** `http://localhost:8000/docs`
- **Health Check:** `http://localhost:8000/health`

---

## 💾 Proof of Data Persistence

Data persistence was verified across container and application restarts:

1. **Create Data:** Sent `POST /tasks` with `{"title": "Container persistence test"}` returning `201 Created`.
2. **Restart Container & App:** Executed `docker compose restart db app`.
3. **Verify Data:** Sent `GET /tasks`. The created row was retrieved intact from PostgreSQL volume `postgres_data`.

---

## 🛠️ API Endpoints Table

| Method | Endpoint | Success Status | Error Status | Description |
| :--- | :--- | :--- | :--- | :--- |
| `GET` | `/` | `200 OK` | — | API root and database engine info |
| `GET` | `/health` | `200 OK` | — | Health check for PostgreSQL & Redis status |
| `GET` | `/tasks` | `200 OK` | — | List all tasks (supports `done` & `search` filters) |
| `GET` | `/tasks/{id}` | `200 OK` | `404 Not Found` | Get a specific task by ID |
| `POST` | `/tasks` | `201 Created` | `400 Bad Request` | Insert a new task into PostgreSQL |
| `PUT` | `/tasks/{id}` | `200 OK` | `400 Bad Request`, `404 Not Found` | Update task title and/or done status |
| `DELETE`| `/tasks/{id}` | `204 No Content` | `404 Not Found` | Remove task row from PostgreSQL |
| `GET` | `/stats` | `200 OK` | — | Statistics calculated via SQL `COUNT()` |
| `POST` | `/reset` | `200 OK` | — | Reset database table to seed state |

---

## 🧪 Terminal Verification (`curl -i` Examples)

### 1. Health Check with Redis & PostgreSQL (`GET /health`)
```http
HTTP/1.1 200 OK
content-type: application/json

{
  "status": "ok",
  "database": "postgres",
  "redis": "connected"
}
```

### 2. List Tasks (`GET /tasks`)
```http
HTTP/1.1 200 OK
content-type: application/json

[
  {"id": 1, "title": "Buy groceries", "done": false},
  {"id": 2, "title": "Read a book", "done": true},
  {"id": 3, "title": "Clean the room", "done": false}
]
```

### 3. Create Task (`POST /tasks`)
```http
HTTP/1.1 201 Created
content-type: application/json

{"id": 4, "title": "Deploy Docker Stack", "done": false}
```

---

## 🛑 Stopping the Stack

```bash
# Stop containers keeping database volume intact
docker compose down

# Stop containers and wipe database volume (clean state)
docker compose down -v
```
