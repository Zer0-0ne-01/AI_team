# Репограф

Рабочее пространство для задач в публичных GitHub-репозиториях. Analyst составляет план, Developer готовит diff, Reviewer проверяет код. Для задачи можно выбрать любой состав из этих трёх ролей.

## Локальный запуск

Из корня проекта в PowerShell запустите сервер.

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements-dev.txt
.\.venv\Scripts\python -m uvicorn app.main:app
```

Для обработки реальных задач задайте `LLM_API_KEY` в окружении сервера до запуска. Поддерживаемые параметры провайдера описаны в [настройках сервера](backend/README.md).

В другом терминале из корня проекта запустите сайт.

```powershell
cd frontend
pnpm install --frozen-lockfile
pnpm dev
```

Откройте [локальное рабочее пространство](http://127.0.0.1:5173). Vite передаёт запросы к API на порт 8000. При отдельном размещении клиента укажите адрес сервера в `VITE_API_URL` перед сборкой.

Кнопка «Демонстрация» воспроизводит подготовленный пример из кейса, включая возврат к разработчику и итоговый diff. Для него достаточно запустить интерфейс.

## Проверки

В каталоге `backend` выполните `.\.venv\Scripts\python -m pytest`. В `frontend` команды `pnpm test` и `pnpm build` проверяют компоненты и сборку. Для браузерных сценариев выполните `pnpm exec playwright install chromium` и `pnpm test:browser`. В Windows с установленным Edge можно задать `$env:PLAYWRIGHT_CHANNEL = 'msedge'` вместо установки Chromium.

## Integration layer

Agent Team MVP: a React/Vite frontend and FastAPI backend that analyzes a public GitHub repository, proposes isolated code changes, and returns a review and unified diff. Repository code is treated as untrusted input and is never executed.

## Requirements

- Python 3.11+
- Optional provider credentials configured only through environment variables

## Configuration

```powershell
Copy-Item .env.example .env
```

Set `LLM_API_KEY` and select `LLM_PROVIDER=openai` or `anthropic` before submitting tasks. The MVP uses this one shared model configuration for all agents. `LLM_MODEL`, `LLM_BASE_URL`, and `LLM_TIMEOUT_SECONDS` are optional. `.env.example` also lists reserved per-agent overrides; they are not read by the MVP backend yet. `GITHUB_TOKEN` is optional and raises the GitHub API rate limit. Search is disabled by default; enable `SEARCH_PROVIDER=duckduckgo` or `tavily` (Tavily requires `TAVILY_API_KEY`). The standalone infrastructure package also has a deterministic `stub` provider for local adapter tests; the backend task pipeline requires a real provider.

## Run locally

```powershell
# Terminal 1: backend
Set-Location backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-dev.txt
uvicorn app.main:app --reload
```

In a second terminal:

```powershell
Set-Location frontend
npm install --no-package-lock
npm run dev
```

Open the Vite URL (normally `http://localhost:5173`). During development, Vite proxies `/api` requests to `http://127.0.0.1:8000`. For a separate production API host, set `VITE_API_URL` at build time.

The demo scenario uses the public `https://github.com/octocat/Hello-World` repository and the request: “Add a CONTRIBUTING.md file with a brief contribution guide.” The app only returns a diff; it never pushes changes to GitHub.

## Tests

From `backend`, run `python -m pytest`. From the repository root, run `python -m pytest tests ai_analyst/agents/analyst/tests` and `python -m unittest discover -s "AI Developer\tests" -p test_agent.py`. From `frontend`, run `npm test` and `npm run build`.

```python
from ai_team.infra.github_validator import validate_github_url
from ai_team.infra.repo_adapter import RepoAdapter
from ai_team.infra.workspace import Workspace

repo = validate_github_url("https://github.com/owner/repository")
snapshot = RepoAdapter().fetch_repo_tree(repo)
workspace = Workspace("task-123")
workspace.init_from_snapshot(snapshot)
# Apply agent edits only to the isolated modified tree.
diff = workspace.get_diff()
```

See [`docs/contracts.md`](docs/contracts.md) for the shared contracts used by Analyst and Developer.
