# AI_team

Python integration layer for the Agent Team MVP. The documented flow supports public GitHub repositories, bounded source context, isolated local workspaces and unified diffs; repository code is treated as untrusted input and is never run by these adapters.

## Requirements

- Python 3.11+
- Optional provider credentials configured only through environment variables

## Installation

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[test]"
Copy-Item .env.example .env
```

Set `GITHUB_TOKEN` if desired to use authenticated GitHub API rate limits. Configure `LLM_PROVIDER` (`stub`, `openai`, or `anthropic`), `LLM_API_KEY`, and optional `LLM_MODEL`/`LLM_BASE_URL`. Search supports `SEARCH_PROVIDER=none|duckduckgo|tavily`; Tavily requires `TAVILY_API_KEY`. The default `.env.example` selects offline-friendly `stub` and `none` providers.

## Tests

```powershell
pytest
```

Network-dependent tests should be marked `@pytest.mark.integration`; the default pytest configuration excludes that marker.

## Usage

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
