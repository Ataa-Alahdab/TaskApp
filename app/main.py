"""
Daily Task Manager & Reminder API
ESOF401 - Software Deployment and Maintenance - Final Assignment

A tiny Flask web API for managing daily tasks (to-do list with due dates
and priorities). Built to demonstrate packaging, CI/CD, and observability
(metrics, logs) rather than to be a feature-complete product.
"""

import json
import logging
import os
import sys
import time
import uuid
from datetime import datetime, date

from flask import Flask, jsonify, request
from prometheus_client import Counter, Histogram, generate_latest, CONTENT_TYPE_LATEST

# ---------------------------------------------------------------------------
# Structured (JSON) logging
# ---------------------------------------------------------------------------
# Every log line is a single JSON object: {"level", "message", "timestamp", ...}
# This is what the Logging phase tool (e.g. Loki / ELK / Graylog) will ingest.

STUDENT_TAG = os.environ.get("STUDENT_TAG", "Ataa Ibrahim Alahdab, 20222022606")


class JsonFormatter(logging.Formatter):
    def format(self, record):
        payload = {
            "timestamp": datetime.utcfromtimestamp(record.created).isoformat() + "Z",
            "level": record.levelname,
            "message": record.getMessage(),
            "logger": record.name,
            "student": STUDENT_TAG,
        }
        if hasattr(record, "extra_fields"):
            payload.update(record.extra_fields)
        return json.dumps(payload)


def build_logger():
    logger = logging.getLogger("taskapp")
    logger.setLevel(logging.INFO)
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())
    logger.handlers = [handler]
    logger.propagate = False
    return logger


log = build_logger()


def log_extra(**fields):
    """Helper to attach structured fields to a log record."""
    return {"extra_fields": fields}


# ---------------------------------------------------------------------------
# Prometheus metrics (Monitoring phase)
# ---------------------------------------------------------------------------

REQUEST_COUNT = Counter(
    "taskapp_requests_total",
    "Total number of HTTP requests",
    ["method", "endpoint", "http_status"],
)

REQUEST_LATENCY = Histogram(
    "taskapp_request_duration_seconds",
    "Request latency in seconds",
    ["endpoint"],
)

TASKS_CREATED = Counter("taskapp_tasks_created_total", "Total number of tasks created")
TASKS_COMPLETED = Counter("taskapp_tasks_completed_total", "Total number of tasks marked complete")
TASKS_DELETED = Counter("taskapp_tasks_deleted_total", "Total number of tasks deleted")

# ---------------------------------------------------------------------------
# In-memory "database" (kept simple on purpose - this is a teaching project)
# ---------------------------------------------------------------------------

TASKS = {}

VALID_PRIORITIES = {"low", "medium", "high"}


def create_app():
    app = Flask(__name__)

    @app.before_request
    def start_timer():
        request._start_time = time.time()

    @app.after_request
    def record_metrics(response):
        endpoint = request.path
        duration = time.time() - getattr(request, "_start_time", time.time())
        REQUEST_LATENCY.labels(endpoint=endpoint).observe(duration)
        REQUEST_COUNT.labels(
            method=request.method, endpoint=endpoint, http_status=response.status_code
        ).inc()
        return response

    # -- Health -------------------------------------------------------------
    @app.route("/health", methods=["GET"])
    def health():
        log.info("Health check requested", extra=log_extra(route="/health"))
        return jsonify(
            {
                "status": "ok",
                "time": datetime.utcnow().isoformat() + "Z",
                "task_count": len(TASKS),
            }
        ), 200

    # -- Metrics --------------------------------------------------------------
    @app.route("/metrics", methods=["GET"])
    def metrics():
        return generate_latest(), 200, {"Content-Type": CONTENT_TYPE_LATEST}

    # -- List + create tasks --------------------------------------------------
    @app.route("/tasks", methods=["GET"])
    def list_tasks():
        status_filter = request.args.get("status")  # "pending" | "done"
        items = list(TASKS.values())
        if status_filter in ("pending", "done"):
            want_done = status_filter == "done"
            items = [t for t in items if t["done"] == want_done]
        items.sort(key=lambda t: (t["done"], t.get("due_date") or "9999-99-99"))
        log.info(
            "Listed tasks",
            extra=log_extra(route="/tasks", count=len(items), filter=status_filter),
        )
        return jsonify(items), 200

    @app.route("/tasks", methods=["POST"])
    def create_task():
        data = request.get_json(silent=True) or {}
        title = (data.get("title") or "").strip()

        if not title:
            log.warning("Rejected task creation: missing title", extra=log_extra(route="/tasks"))
            return jsonify({"error": "title is required"}), 400

        priority = data.get("priority", "medium")
        if priority not in VALID_PRIORITIES:
            log.warning(
                "Rejected task creation: invalid priority",
                extra=log_extra(route="/tasks", priority=priority),
            )
            return jsonify({"error": f"priority must be one of {sorted(VALID_PRIORITIES)}"}), 400

        due_date = data.get("due_date")  # expected "YYYY-MM-DD", optional
        if due_date:
            try:
                date.fromisoformat(due_date)
            except ValueError:
                log.warning(
                    "Rejected task creation: bad due_date format",
                    extra=log_extra(route="/tasks", due_date=due_date),
                )
                return jsonify({"error": "due_date must be YYYY-MM-DD"}), 400

        task_id = str(uuid.uuid4())
        task = {
            "id": task_id,
            "title": title,
            "priority": priority,
            "due_date": due_date,
            "done": False,
            "created_at": datetime.utcnow().isoformat() + "Z",
        }
        TASKS[task_id] = task
        TASKS_CREATED.inc()
        log.info("Task created", extra=log_extra(route="/tasks", task_id=task_id, title=title))
        return jsonify(task), 201

    # -- Update + delete a single task -----------------------------------------
    @app.route("/tasks/<task_id>", methods=["GET"])
    def get_task(task_id):
        task = TASKS.get(task_id)
        if not task:
            log.warning("Task not found", extra=log_extra(route="/tasks/<id>", task_id=task_id))
            return jsonify({"error": "task not found"}), 404
        return jsonify(task), 200

    @app.route("/tasks/<task_id>", methods=["PATCH"])
    def update_task(task_id):
        task = TASKS.get(task_id)
        if not task:
            log.warning(
                "Rejected update: task not found",
                extra=log_extra(route="/tasks/<id>", task_id=task_id),
            )
            return jsonify({"error": "task not found"}), 404

        data = request.get_json(silent=True) or {}

        if "title" in data:
            new_title = (data["title"] or "").strip()
            if not new_title:
                return jsonify({"error": "title cannot be empty"}), 400
            task["title"] = new_title

        if "priority" in data:
            if data["priority"] not in VALID_PRIORITIES:
                return jsonify({"error": f"priority must be one of {sorted(VALID_PRIORITIES)}"}), 400
            task["priority"] = data["priority"]

        if "due_date" in data:
            if data["due_date"]:
                try:
                    date.fromisoformat(data["due_date"])
                except ValueError:
                    return jsonify({"error": "due_date must be YYYY-MM-DD"}), 400
            task["due_date"] = data["due_date"]

        if "done" in data:
            was_done = task["done"]
            task["done"] = bool(data["done"])
            if task["done"] and not was_done:
                TASKS_COMPLETED.inc()
                log.info(
                    "Task marked complete",
                    extra=log_extra(route="/tasks/<id>", task_id=task_id),
                )

        log.info("Task updated", extra=log_extra(route="/tasks/<id>", task_id=task_id))
        return jsonify(task), 200

    @app.route("/tasks/<task_id>", methods=["DELETE"])
    def delete_task(task_id):
        task = TASKS.pop(task_id, None)
        if not task:
            log.warning(
                "Rejected delete: task not found",
                extra=log_extra(route="/tasks/<id>", task_id=task_id),
            )
            return jsonify({"error": "task not found"}), 404
        TASKS_DELETED.inc()
        log.info("Task deleted", extra=log_extra(route="/tasks/<id>", task_id=task_id))
        return jsonify({"deleted": task_id}), 200

    # -- Simulate an error, useful for demonstrating error logs/traces --------
    @app.route("/tasks/_boom", methods=["GET"])
    def boom():
        log.error(
            "Simulated internal error triggered for observability demo",
            extra=log_extra(route="/tasks/_boom"),
        )
        return jsonify({"error": "simulated internal error"}), 500

    @app.errorhandler(404)
    def not_found(e):
        return jsonify({"error": "not found"}), 404

    return app


app = create_app()

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port)
