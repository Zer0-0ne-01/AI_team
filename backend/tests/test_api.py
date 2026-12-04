from fastapi.testclient import TestClient

from app.agents import AnalystAgent, DeveloperAgent, ReviewerAgent
from app.config import Settings
from app.main import create_app
from app.schemas import TaskStatus


def test_app_wires_real_agent_implementations(tmp_path):
    app = create_app(Settings(database_path=tmp_path / "tasks.sqlite3", cors_origins=()))
    orchestrator = app.state.orchestrator

    assert isinstance(orchestrator.analyst, AnalystAgent)
    assert isinstance(orchestrator.developer, DeveloperAgent)
    assert isinstance(orchestrator.reviewer, ReviewerAgent)


class RecordingOrchestrator:
    def __init__(self):
        self.task_ids = []

    def run(self, task_id):
        self.task_ids.append(task_id)


def make_client(tmp_path):
    app = create_app(Settings(database_path=tmp_path / "tasks.sqlite3", cors_origins=()))
    app.state.orchestrator = RecordingOrchestrator()
    return TestClient(app)


def test_health_checks_database(tmp_path):
    with make_client(tmp_path) as client:
        response = client.get("/api/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "ok"}


def test_create_task_and_get_persisted_status(tmp_path):
    with make_client(tmp_path) as client:
        created = client.post(
            "/api/tasks",
            json={
                "repository_url": "https://github.com/example/project.git",
                "prompt": "  Add a feature  ",
            },
        )
        task_id = created.json()["task_id"]
        fetched = client.get(f"/api/tasks/{task_id}")

    assert created.status_code == 202
    assert created.json()["status"] == "created"
    assert created.json()["repository_url"] == "https://github.com/example/project"
    assert created.json()["prompt"] == "Add a feature"
    assert fetched.status_code == 200
    assert fetched.json()["task_id"] == task_id
    assert fetched.json()["status"] == "created"
    assert client.app.state.orchestrator.task_ids == [task_id]


def test_rejects_non_github_or_malformed_repository_urls(tmp_path):
    with make_client(tmp_path) as client:
        for repository_url in (
            "http://github.com/example/project",
            "https://github.com.evil.example/example/project",
            "https://github.com/example/project/tree/main",
        ):
            response = client.post(
                "/api/tasks",
                json={"repository_url": repository_url, "prompt": "Fix a bug"},
            )
            assert response.status_code == 422
            assert response.json()["error"]["code"] == "validation_error"


def test_task_errors_use_the_api_error_contract(tmp_path):
    with make_client(tmp_path) as client:
        missing = client.get("/api/tasks/unknown")
        not_ready = client.get("/api/tasks/unknown/result")
        created = client.post(
            "/api/tasks",
            json={"repository_url": "https://github.com/example/project", "prompt": "Fix a bug"},
        )
        result = client.get(f"/api/tasks/{created.json()['task_id']}/result")

    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "task_not_found"
    assert not_ready.status_code == 404
    assert result.status_code == 409
    assert result.json()["error"]["code"] == "result_not_ready"


def test_task_status_contract_restricts_transitions():
    assert TaskStatus.CREATED.can_transition_to(TaskStatus.FETCHING_REPOSITORY)
    assert not TaskStatus.DEVELOPING.can_transition_to(TaskStatus.ANALYZING)
    assert TaskStatus.REVIEWING.can_transition_to(TaskStatus.COMPLETED)
    assert TaskStatus.REVISION.can_transition_to(TaskStatus.DEVELOPING)
    assert not TaskStatus.COMPLETED.can_transition_to(TaskStatus.FAILED)


def test_team_selection_is_validated_and_persisted(tmp_path):
    payload = {"repository_url": "https://github.com/example/project", "prompt": "Review this function"}
    with make_client(tmp_path) as client:
        for invalid in [[], ["unknown"], ["analyst", "analyst"]]:
            assert client.post("/api/tasks", json={**payload, "agents": invalid}).status_code == 422
        response = client.post("/api/tasks", json={**payload, "agents": ["reviewer"]})
        assert response.status_code == 202
        task = client.get("/api/tasks/" + response.json()["task_id"]).json()
        assert task["agents"] == ["reviewer"]


def test_existing_tasks_keep_the_full_team_after_migration(tmp_path):
    from app.database import Database
    from app.repositories.tasks import TaskRepository
    from app.schemas import AgentName

    database = Database(tmp_path / "old.sqlite3")
    database.initialize()
    tasks = TaskRepository(database)
    original = tasks.create("https://github.com/example/project", "Check tests")
    with database.connect() as connection:
        connection.execute("ALTER TABLE tasks DROP COLUMN agents")
    database.initialize()
    database.initialize()
    assert tasks.get(original.task_id).agents == list(AgentName)
