# Backend

FastAPI backend for the Agent Team MVP. The current slice includes the shared
agent contracts (B1), the FastAPI/SQLite foundation (B2), and the initial task
API (B3): task creation and status/result retrieval. The API queues each task
for the B4 orchestrator, which fetches the GitHub repository, runs the Analyst,
Developer, and Reviewer interfaces in order, and persists each result.
The agents are explicit stubs until their real implementations are connected;
the stub reviewer therefore completes tasks with warnings.

## Run locally

From this directory, create and activate a virtual environment, then install
the dependencies:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-dev.txt
uvicorn app.main:app --reload
```

The API is available at `http://127.0.0.1:8000`. Interactive API
documentation is at `/docs`.

SQLite is stored at `data/agent_team.sqlite3` by default. Set `DATABASE_PATH`
to change its location. Set `CORS_ORIGINS` to a comma-separated list to
override the default Vite origins (`http://localhost:5173` and
`http://127.0.0.1:5173`).

## API

- `GET /api/health` checks the API and SQLite connection.
- `POST /api/tasks` validates a public GitHub HTTPS URL and task prompt, saves
  the task, queues orchestration, and returns its ID and initial `created`
  status (`202 Accepted`).
- `GET /api/tasks/{task_id}` returns the task and current status.
- `GET /api/tasks/{task_id}/result` returns completed results and the ordered
  agent run history; responds with `409 result_not_ready` while the task is
  still running.

Errors use the `{"error": {"code": "...", "message": "...", "details": ...}}`
shape. Tests run with `python -m pytest`.

Task status transitions follow the pipeline:
`created → fetching_repository → analyzing → developing → reviewing`.
Review can finish as `completed`, `completed_with_warnings`, or `failed`, or
enter `revision → developing` for up to two correction cycles; any active
stage can fail. Terminal statuses cannot transition further.
