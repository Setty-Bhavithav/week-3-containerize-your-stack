from fastapi.testclient import TestClient
from main import app

client = TestClient(app)


def setup_module(module):
    client.post("/reset")


def test_root_endpoint():
    response = client.get("/")
    assert response.status_code == 200
    data = response.json()
    assert data["name"] == "Task API"
    assert data["version"] == "1.0"
    assert "/tasks" in data["endpoints"]


def test_health_endpoint():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_get_tasks():
    client.post("/reset")
    response = client.get("/tasks")
    assert response.status_code == 200
    tasks = response.json()
    assert isinstance(tasks, list)
    assert len(tasks) >= 3


def test_get_single_task():
    client.post("/reset")
    response = client.get("/tasks/1")
    assert response.status_code == 200
    assert response.json()["id"] == 1


def test_get_task_not_found():
    response = client.get("/tasks/999")
    assert response.status_code == 404
    assert response.json() == {"error": "Task 999 not found"}


def test_create_task():
    response = client.post("/tasks", json={"title": "Buy milk"})
    assert response.status_code == 201
    data = response.json()
    assert data["title"] == "Buy milk"
    assert data["done"] is False
    assert "id" in data


def test_create_task_validation():
    response = client.post("/tasks", json={})
    assert response.status_code == 400
    assert "error" in response.json()


def test_update_task():
    create_res = client.post("/tasks", json={"title": "Original"})
    task_id = create_res.json()["id"]

    update_res = client.put(f"/tasks/{task_id}", json={"title": "Updated", "done": True})
    assert update_res.status_code == 200
    assert update_res.json()["title"] == "Updated"
    assert update_res.json()["done"] is True


def test_update_task_not_found():
    response = client.put("/tasks/9999", json={"title": "Updated"})
    assert response.status_code == 404
    assert response.json() == {"error": "Task 9999 not found"}


def test_delete_task():
    create_res = client.post("/tasks", json={"title": "To Delete"})
    task_id = create_res.json()["id"]

    delete_res = client.delete(f"/tasks/{task_id}")
    assert delete_res.status_code == 204

    get_res = client.get(f"/tasks/{task_id}")
    assert get_res.status_code == 404


def test_delete_task_not_found():
    response = client.delete("/tasks/9999")
    assert response.status_code == 404
    assert response.json() == {"error": "Task 9999 not found"}


def test_stats_and_reset():
    stats_res = client.get("/stats")
    assert stats_res.status_code == 200
    assert "total" in stats_res.json()

    reset_res = client.post("/reset")
    assert reset_res.status_code == 200
    assert len(reset_res.json()["tasks"]) == 3
