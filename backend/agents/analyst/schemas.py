
"""Модели данных для ИИ-агента-аналитика."""

from pydantic import BaseModel, Field, field_validator


class AnalystInput(BaseModel):
    """Входные данные, которые получает ИИ-аналитик."""

    task: str = Field(
        min_length=1,
        description="Задача, которую пользователь хочет реализовать в репозитории.",
    )

    repository_tree: list[str] = Field(
        default_factory=list,
        description="Список путей к файлам и папкам репозитория.",
    )

    file_contents: dict[str, str] = Field(
        default_factory=dict,
        description="Содержимое файлов репозитория: путь к файлу и его текст.",
    )

    @field_validator("task")
    @classmethod
    def validate_task(cls, value: str) -> str:
        """Проверяет, что задача не пустая."""
        value = value.strip()

        if not value:
            raise ValueError("Задача не может быть пустой.")

        return value

    @field_validator("repository_tree")
    @classmethod
    def validate_repository_tree(cls, value: list[str]) -> list[str]:
        """Проверяет пути в дереве репозитория."""
        paths = [path.strip() for path in value]

        if any(not path for path in paths):
            raise ValueError(
                "Пути в дереве репозитория не могут быть пустыми."
            )

        return paths

    @field_validator("file_contents")
    @classmethod
    def validate_file_contents(
        cls,
        value: dict[str, str],
    ) -> dict[str, str]:
        """Проверяет пути к файлам с переданным содержимым."""
        normalized = {}

        for path, content in value.items():
            clean_path = path.strip()

            if not clean_path:
                raise ValueError("Путь к файлу не может быть пустым.")

            normalized[clean_path] = content

        return normalized


class RelevantFile(BaseModel):
    """Файл репозитория, который важен для выполнения задачи."""

    path: str = Field(
        description="Путь к файлу относительно корня репозитория."
    )

    reason: str = Field(
        description="Почему этот файл необходим для выполнения задачи."
    )


class AnalysisResult(BaseModel):
    """Результат анализа задачи и репозитория."""

    task_summary: str = Field(
        description="Краткое описание того, как аналитик понял задачу пользователя."
    )

    repository_summary: str = Field(
        description="Краткое описание структуры и назначения репозитория."
    )

    relevant_files: list[RelevantFile] = Field(
        default_factory=list,
        description="Список файлов, которые относятся к задаче.",
    )

    implementation_plan: list[str] = Field(
        default_factory=list,
        description="Последовательный план выполнения задачи.",
    )

    acceptance_criteria: list[str] = Field(
        default_factory=list,
        description="Условия, по которым можно проверить успешность реализации.",
    )

    risks: list[str] = Field(
        default_factory=list,
        description="Возможные проблемы, ограничения и неясности задачи.",
    )
