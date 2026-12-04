# Backend

FastAPI backend for the Agent Team MVP. It provides the shared agent contracts
(B1), FastAPI/SQLite foundation (B2), task API (B3), orchestration and bounded
review/revision flow (B4), and real Analyst, Developer, and Reviewer agents
(B5). The pipeline fetches a public GitHub repository, passes validated
intermediate results between agents, and persists every agent run.

## Run locally

From this directory, create and activate a virtual environment, then install
the dependencies:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-dev.txt
Copy-Item ..\.env.example ..\.env
uvicorn app.main:app --reload
```

The API is available at `http://127.0.0.1:8000`. Interactive API
documentation is at `/docs`.

The frontend runs from `../frontend` with `npm install --no-package-lock` and
`npm run dev`. Vite proxies `/api` to this backend during local development.
The demo repository is `https://github.com/octocat/Hello-World`; request:
“Add a CONTRIBUTING.md file with a brief contribution guide.”

SQLite is stored at `data/agent_team.sqlite3` by default. Set `DATABASE_PATH`
to change its location. Set `CORS_ORIGINS` to a comma-separated list to
override the default Vite origins (`http://localhost:5173` and
`http://127.0.0.1:5173`).

Set `LLM_API_KEY` in the repository-root `.env` to enable agent requests.
`LLM_PROVIDER` supports `openai` (default) and `anthropic`; optionally set
`LLM_MODEL`, `LLM_BASE_URL`, and `LLM_TIMEOUT_SECONDS` (default `60`). The
MVP shares these settings across all three agents. Per-agent override names in
`.env.example` are reserved for future routing and are not read yet. The backend
loads that `.env` file and also accepts environment variables.
Without a configured key, submitted tasks end in `failed` with an
`agent_provider_failed` result rather than returning stub output.

Optional technical search can be enabled with `SEARCH_PROVIDER=duckduckgo` or
`SEARCH_PROVIDER=tavily`; Tavily requires `TAVILY_API_KEY`. Search failures are
logged and do not stop the Analyst. Set `GITHUB_TOKEN` to use authenticated
GitHub API rate limits.

## API

- `GET /api/health` checks the API and SQLite connection.
- `POST /api/tasks` accepts a public GitHub HTTPS URL, a task prompt and an optional
  `agents` array with one to three distinct values from `analyst`, `developer` and
  `reviewer`. Omitting the array selects all three. The endpoint saves
  the task, queues orchestration, and returns its ID and initial `created`
  status (`202 Accepted`).
- `GET /api/tasks/{task_id}` returns the task and current status.
- `GET /api/tasks/{task_id}/result` returns completed results and the ordered
  agent run history; responds with `409 result_not_ready` while the task is
  still running.

Errors use the `{"error": {"code": "...", "message": "...", "details": ...}}`
shape. Tests run with `python -m pytest`.

The default three-role team follows this pipeline:
`created → fetching_repository → analyzing → developing → reviewing`.
Review can finish as `completed`, `completed_with_warnings`, or `failed`, or
enter `revision → developing` for up to two correction cycles; any active
stage can fail. Terminal statuses cannot transition further.

Tasks skip roles that were not selected. A standalone reviewer inspects the
existing repository files. A review without a developer ends with its verdict
and findings. Only teams with both a developer and a reviewer can enter revision.
