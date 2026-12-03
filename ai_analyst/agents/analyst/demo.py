"""Демонстрация работы ИИ-агента-аналитика."""

import json
from dataclasses import dataclass

from ai_analyst.agents.analyst.agent import AnalystAgent


@dataclass
class DemoRepositoryFile:
    """Файл демонстрационного репозитория."""

    path: str
    content: str


@dataclass
class DemoRepository:
    """Снимок демонстрационного репозитория."""

    default_branch: str
    tree: tuple[str, ...]
    files: tuple[DemoRepositoryFile, ...]


class DemoLLMClient:
    """Имитация ответа языковой модели для демонстрации."""

    def complete(self, messages: list[dict[str, str]]) -> str:
        """Возвращает заранее подготовленный результат анализа."""

        return json.dumps(
            {
                "task_summary": (
                    "Добавить безопасную авторизацию пользователей."
                ),
                "repository_summary": (
                    "Python-проект с отдельными модулями авторизации, "
                    "моделями пользователей и тестами."
                ),
                "relevant_files": [
                    {
                        "path": "auth/service.py",
                        "reason": (
                            "Содержит основную функцию авторизации."
                        ),
                    },
                    {
                        "path": "auth/repository.py",
                        "reason": (
                            "Отвечает за получение данных пользователей."
                        ),
                    },
                    {
                        "path": "models/user.py",
                        "reason": "Содержит модель пользователя.",
                    },
                    {
                        "path": "tests/test_auth.py",
                        "reason": "Содержит тесты авторизации.",
                    },
                ],
                "implementation_plan": [
                    "Изучить текущую функцию авторизации.",
                    "Реализовать проверку учётных данных.",
                    "Добавить обработку неверного пароля.",
                    "Дополнить тесты авторизации.",
                ],
                "acceptance_criteria": [
                    "Авторизация работает с корректными данными.",
                    "Неверные учётные данные отклоняются.",
                    "Тесты авторизации проходят успешно.",
                ],
                "risks": [
                    "Необходимо предусмотреть безопасное хранение паролей."
                ],
            },
            ensure_ascii=False,
        )


def main():
    """Запускает демонстрацию анализа репозитория."""

    repository = DemoRepository(
        default_branch="main",
        tree=(
            "main.py",
            "auth/__init__.py",
            "auth/service.py",
            "auth/repository.py",
            "models/user.py",
            "tests/test_auth.py",
            "requirements.txt",
        ),
        files=(
            DemoRepositoryFile(
                path="main.py",
                content="from auth.service import authenticate",
            ),
            DemoRepositoryFile(
                path="auth/service.py",
                content=(
                    "def authenticate(username, password):\n"
                    "    return None\n"
                ),
            ),
            DemoRepositoryFile(
                path="auth/repository.py",
                content="class UserRepository:\n    pass\n",
            ),
            DemoRepositoryFile(
                path="models/user.py",
                content="class User:\n    pass\n",
            ),
            DemoRepositoryFile(
                path="tests/test_auth.py",
                content="def test_authenticate():\n    pass\n",
            ),
        ),
    )

    agent = AnalystAgent(llm_client=DemoLLMClient())

    result = agent.analyze(
        "Добавить безопасную авторизацию пользователей.",
        repository,
    )

    print("РЕЗУЛЬТАТ АНАЛИЗА")
    print("=" * 50)
    print(json.dumps(result, ensure_ascii=False, indent=2))

    print("\nПРОВЕРКА РЕЗУЛЬТАТА")
    print("=" * 50)

    available_paths = set(repository.tree)

    for file in result["relevant_files"]:
        assert file["path"] in available_paths
        assert file["content"] is not None

    assert result["implementation_plan"]
    assert result["acceptance_criteria"]

    print("Все проверки пройдены.")
    print("Релевантные файлы существуют в репозитории.")
    print("План реализации и критерии приёмки сформированы.")


if __name__ == "__main__":
    main()
