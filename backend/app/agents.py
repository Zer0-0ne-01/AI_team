from typing import Protocol

from app.integrations.github import RepositorySnapshot
from app.schemas import (
    AnalysisResult,
    DevelopmentResult,
    ReviewIssue,
    ReviewResult,
    ReviewStatus,
)


class Analyst(Protocol):
    def analyze(self, prompt: str, repository: RepositorySnapshot) -> AnalysisResult: ...


class Developer(Protocol):
    def develop(
        self,
        prompt: str,
        analysis: AnalysisResult,
        repository: RepositorySnapshot,
        previous_review: ReviewResult | None,
    ) -> DevelopmentResult: ...


class Reviewer(Protocol):
    def review(
        self,
        prompt: str,
        analysis: AnalysisResult,
        development: DevelopmentResult,
        previous_review: ReviewResult | None,
    ) -> ReviewResult: ...


class StubAnalyst:
    def analyze(self, prompt: str, repository: RepositorySnapshot) -> AnalysisResult:
        return AnalysisResult(
            task_summary=f"Запрос пользователя: {prompt}",
            repository_summary=(
                f"Ветка по умолчанию: {repository.default_branch}; "
                f"файлов в дереве: {len(repository.tree)}."
            ),
            relevant_files=[
                {
                    "path": file.path,
                    "reason": "Файл получен интеграцией репозитория; требуется анализ агентом.",
                    "content": file.content,
                }
                for file in repository.files
            ],
            implementation_plan=["Подключить AI Analyst для подготовки настоящего плана."],
            acceptance_criteria=["Проверить выполнение исходного запроса после подключения AI-агентов."],
            risks=["AI Analyst пока заменён заглушкой."],
        )


class StubDeveloper:
    def develop(
        self,
        prompt: str,
        analysis: AnalysisResult,
        repository: RepositorySnapshot,
        previous_review: ReviewResult | None,
    ) -> DevelopmentResult:
        return DevelopmentResult(
            summary="Изменения не генерировались: AI Developer пока заменён заглушкой.",
            changed_files=[],
            diff="",
            notes=["Подключите AI Developer для реализации задачи."],
        )


class StubReviewer:
    def review(
        self,
        prompt: str,
        analysis: AnalysisResult,
        development: DevelopmentResult,
        previous_review: ReviewResult | None,
    ) -> ReviewResult:
        return ReviewResult(
            status=ReviewStatus.REJECTED,
            summary="Ревью невозможно подтвердить: AI Reviewer пока заменён заглушкой.",
            issues=[
                ReviewIssue(
                    file="(not applicable)",
                    description="Реальные изменения кода и проверка требований ещё не подключены.",
                    severity="major",
                )
            ],
            required_changes=["Подключить AI Developer и AI Reviewer."],
        )
