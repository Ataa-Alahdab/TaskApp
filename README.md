# Daily Task Manager & Reminder API

ESOF401 — Software Deployment and Maintenance — Final Assignment
**Student:** _REPLACE_WITH_NAME_AND_STUDENT_ID_

A small Flask web API for managing daily tasks (to-do list with priority and
due date), built to demonstrate packaging, CI/CD and observability — not to
be a feature-complete product.

## Chosen tools (3, from 3 different phases)

| Phase       | Tool                     |
|-------------|--------------------------|
| Packaging   | Docker (Engine + Compose) |
| Deployment (CI/CD) | GitHub Actions     |
| Monitoring  | Prometheus + Grafana     |

See the report for the justification of each choice.

## API endpoints

| Method | Path            | Description                              |
|--------|-----------------|-------------------------------------------|
| GET    | `/health`       | Health check (status + current task count) |
| GET    | `/metrics`      | Prometheus metrics                        |
| GET    | `/tasks`        | List tasks (`?status=pending|done` filter) |
| POST   | `/tasks`        | Create a task `{title, priority, due_date}` |
| GET    | `/tasks/<id>`   | Get one task                              |
| PATCH  | `/tasks/<id>`   | Update a task (title / priority / due_date / done) |
| DELETE | `/tasks/<id>`   | Delete a task                             |
| GET    | `/tasks/_boom`  | Deliberately returns a 500, for demoing error logs/metrics |

Example:

```bash
curl -X POST http://localhost:5000/tasks \
  -H "Content-Type: application/json" \
  -d '{"title": "Submit ESOF401 assignment", "priority": "high", "due_date": "2026-12-25"}'
```

## Run locally (without Docker)

```bash
pip install -r requirements.txt
python -m pytest -v          # run the automated tests
python -m app.main           # starts on http://localhost:5000
```

## Run the full stack (app + Prometheus + Grafana)

Requires Docker and Docker Compose.

```bash
docker compose up --build
```

Then open:

- App: http://localhost:5000/health
- Prometheus: http://localhost:9090 (Status → Targets should show `taskapp` as UP)
- Grafana: http://localhost:3000 (login `admin` / `admin`, or just open as anonymous
  viewer) → the "Task App - Observability Dashboard" is auto-provisioned.

### Generate some traffic (for the dashboard / screenshots)

```bash
# A burst of normal requests
for i in $(seq 1 30); do
  curl -s -X POST http://localhost:5000/tasks \
    -H "Content-Type: application/json" \
    -d "{\"title\": \"Task $i\", \"priority\": \"low\"}" > /dev/null
done

curl -s http://localhost:5000/tasks > /dev/null

# A few errors, to show up in the error-rate panel / logs
for i in $(seq 1 5); do curl -s http://localhost:5000/tasks/_boom > /dev/null; done
```

Then refresh the Grafana dashboard to see the request rate, response time,
and error panels update.

## Logs

The app logs structured JSON to stdout (info / warning / error levels), e.g.:

```json
{"timestamp": "2026-12-20T12:00:00.000000Z", "level": "INFO", "message": "Task created", "logger": "taskapp", "student": "...", "route": "/tasks", "task_id": "...", "title": "..."}
```

View them with:

```bash
docker logs taskapp -f
```

## CI/CD pipeline

`.github/workflows/ci.yml` runs on every push to `main`:

1. **build** — checks out the code, sets up Python
2. **test** — installs dependencies and runs `pytest`
3. **package** — builds the Docker image and smoke-tests it (`/health`)

## Project layout

```
app/                     Flask application
tests/                   pytest automated tests
monitoring/              Prometheus + Grafana configuration
.github/workflows/ci.yml GitHub Actions pipeline
Dockerfile               Container image definition
docker-compose.yml       Runs app + Prometheus + Grafana together
```

## Environment variables

| Variable      | Default | Purpose                                   |
|---------------|---------|--------------------------------------------|
| `PORT`        | 5000    | Port the Flask app listens on              |
| `STUDENT_TAG` | (none)  | Printed in every log line, for evidence that logs belong to this student |

No secrets, passwords or tokens are required to run this project.
