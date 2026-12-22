"""
Automated tests for the Daily Task Manager API.
Run with: pytest -v
These are also run automatically in the CI/CD pipeline (see .github/workflows/ci.yml).
"""

import json
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import pytest
from app.main import create_app, TASKS


@pytest.fixture
def client():
    app = create_app()
    app.config["TESTING"] = True
    TASKS.clear()
    with app.test_client() as client:
        yield client
    TASKS.clear()


def test_health_endpoint(client):
    resp = client.get("/health")
    assert resp.status_code == 200
    body = resp.get_json()
    assert body["status"] == "ok"
    assert "task_count" in body


def test_metrics_endpoint_exposes_prometheus_format(client):
    resp = client.get("/metrics")
    assert resp.status_code == 200
    assert b"taskapp_requests_total" in resp.data


def test_create_task_requires_title(client):
    resp = client.post("/tasks", json={})
    assert resp.status_code == 400
    assert "error" in resp.get_json()


def test_create_list_update_delete_task_lifecycle(client):
    # Create
    resp = client.post(
        "/tasks", json={"title": "Submit assignment", "priority": "high", "due_date": "2026-12-25"}
    )
    assert resp.status_code == 201
    task = resp.get_json()
    task_id = task["id"]
    assert task["title"] == "Submit assignment"
    assert task["done"] is False

    # List
    resp = client.get("/tasks")
    assert resp.status_code == 200
    tasks = resp.get_json()
    assert any(t["id"] == task_id for t in tasks)

    # Update (mark complete)
    resp = client.patch(f"/tasks/{task_id}", json={"done": True})
    assert resp.status_code == 200
    assert resp.get_json()["done"] is True

    # List filtered by done
    resp = client.get("/tasks?status=done")
    assert resp.status_code == 200
    assert any(t["id"] == task_id for t in resp.get_json())

    # Delete
    resp = client.delete(f"/tasks/{task_id}")
    assert resp.status_code == 200

    # Confirm gone
    resp = client.get(f"/tasks/{task_id}")
    assert resp.status_code == 404


def test_invalid_priority_rejected(client):
    resp = client.post("/tasks", json={"title": "Bad task", "priority": "urgent!"})
    assert resp.status_code == 400


def test_invalid_due_date_rejected(client):
    resp = client.post("/tasks", json={"title": "Bad date", "due_date": "25-12-2026"})
    assert resp.status_code == 400


def test_simulated_error_endpoint_returns_500(client):
    resp = client.get("/tasks/_boom")
    assert resp.status_code == 500
