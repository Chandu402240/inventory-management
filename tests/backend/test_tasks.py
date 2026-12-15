"""Tests for the /api/tasks endpoints."""
import pytest

import main


@pytest.fixture(autouse=True)
def clear_tasks():
    main.tasks.clear()
    yield
    main.tasks.clear()


def _create(client, title="Check stock"):
    return client.post(
        "/api/tasks",
        json={"title": title, "priority": "high", "dueDate": "2025-12-31"},
    )


def test_get_tasks_empty(client):
    response = client.get("/api/tasks")
    assert response.status_code == 200
    assert response.json() == []


def test_create_task(client):
    response = _create(client)
    assert response.status_code == 201
    data = response.json()
    assert data["title"] == "Check stock"
    assert data["status"] == "pending"
    assert client.get("/api/tasks").json() == [data]


def test_create_task_blank_title(client):
    response = _create(client, title="   ")
    assert response.status_code == 400


def test_toggle_task(client):
    task_id = _create(client).json()["id"]
    assert client.patch(f"/api/tasks/{task_id}").json()["status"] == "completed"
    assert client.patch(f"/api/tasks/{task_id}").json()["status"] == "pending"


def test_delete_task(client):
    task_id = _create(client).json()["id"]
    assert client.delete(f"/api/tasks/{task_id}").status_code == 200
    assert client.get("/api/tasks").json() == []


def test_unknown_task_returns_404(client):
    assert client.patch("/api/tasks/nope").status_code == 404
    assert client.delete("/api/tasks/nope").status_code == 404
