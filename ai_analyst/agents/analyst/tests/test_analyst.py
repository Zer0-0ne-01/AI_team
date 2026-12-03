
"""Тесты для проверки работы ИИ-агента-аналитика."""

import unittest
from dataclasses import dataclass

from ai_analyst.agents.analyst.agent import AnalystAgent


@dataclass
class FakeRepositoryFile:
    """Имитация файла из снимка репозитория."""

    path: str
    content: str


@dataclass
class FakeRepositorySnapshot:
    """Имитация снимка GitHub-репозитория."""

    default_branch: str
    tree: tuple[str, ...]
    files: tuple[FakeRepositoryFile, ...]


class FakeLLMClient:
    """Имитация синхронного клиента языковой модели."""

    def __init__(self, response: str):
        """Сохраняет заранее подготовленный ответ модели."""
        self.response = response
        self.received_messages = None

    def complete(self, messages: list[dict[str, str]]) -> str:
        """Имитирует отправку сообщений языковой модели."""
        self.received_messages = messages
        return self.response


class TestAnalystAgent(unittest.TestCase):
    """Проверки основных функций аналитика."""

    def setUp(self):
        """Создаёт тестовый репозиторий."""
        self.repository = FakeRepositorySnapshot(
            default_branch="main",
            tree=(
                "main.py",
                "auth.py",
                "tests/test_auth.py",
            ),
            files=(
                FakeRepositoryFile(
                    path="main.py",
                    content="from auth import authenticate",
                ),
                FakeRepositoryFile(
                    path="auth.py",
                    content="def authenticate(): pass",
                ),
            ),
        )

    def test_successful_analysis(self):
        """Проверяет успешное выполнение анализа задачи."""

        fake_response = """
        {
            "task_summary": "Добавить функцию авторизации.",
            "repository_summary": "Небольшой Python-проект.",
            "relevant_files": [
                {
                    "path": "auth.py",
                    "reason": "В этом файле находится логика авторизации."
                }
            ],
            "implementation_plan": [
                "Изучить текущую реализацию.",
                "Добавить проверку учётных данных."
            ],
            "acceptance_criteria": [
                "Пользователь может войти в систему."
            ],
            "risks": [
                "Необходимо проверить обработку неверного пароля."
            ]
        }
        """

        fake_client = FakeLLMClient(fake_response)
        agent = AnalystAgent(llm_client=fake_client)

        result = agent.analyze(
            "Добавить авторизацию пользователей.",
            self.repository,
        )

        self.assertEqual(
            result["task_summary"],
            "Добавить функцию авторизации.",
        )
        self.assertEqual(len(result["relevant_files"]), 1)
        self.assertEqual(
            result["relevant_files"][0]["path"],
            "auth.py",
        )
        self.assertEqual(
            result["relevant_files"][0]["content"],
            "def authenticate(): pass",
        )
        self.assertTrue(result["implementation_plan"])
        self.assertIsNotNone(fake_client.received_messages)

    def test_repository_context(self):
        """Проверяет передачу структуры и содержимого репозитория."""

        fake_response = """
        {
            "task_summary": "Добавить авторизацию.",
            "repository_summary": "Python-проект.",
            "relevant_files": [],
            "implementation_plan": [],
            "acceptance_criteria": [],
            "risks": []
        }
        """

        fake_client = FakeLLMClient(fake_response)
        agent = AnalystAgent(llm_client=fake_client)

        agent.analyze(
            "Добавить авторизацию.",
            self.repository,
        )

        messages = fake_client.received_messages
        self.assertIsNotNone(messages)

        system_prompt = messages[0]["content"]
        user_prompt = messages[1]["content"]

        self.assertIn("AI Analyst", system_prompt)
        self.assertIn("Добавить авторизацию.", user_prompt)
        self.assertIn("main.py", user_prompt)
        self.assertIn("auth.py", user_prompt)
        self.assertIn("tests/test_auth.py", user_prompt)
        self.assertIn("def authenticate(): pass", user_prompt)
        self.assertIn("недоверенными данными", user_prompt)

    def test_repository_tree_limits(self):
        """Проверяет ограничения размера дерева репозитория."""

        large_repository = FakeRepositorySnapshot(
            default_branch="main",
            tree=tuple(
                f"folder_{index}/file.py"
                for index in range(2500)
            ),
            files=(),
        )

        fake_response = """
        {
            "task_summary": "Проверка ограничений.",
            "repository_summary": "Тестовый проект.",
            "relevant_files": [],
            "implementation_plan": [],
            "acceptance_criteria": [],
            "risks": []
        }
        """

        fake_client = FakeLLMClient(fake_response)
        agent = AnalystAgent(llm_client=fake_client)

        agent.analyze(
            "Проверить размер дерева.",
            large_repository,
        )

        user_prompt = fake_client.received_messages[1]["content"]

        tree_section = user_prompt.split(
            "Структура репозитория:\n",
            1,
        )[1].split(
            "\n\nСодержимое файлов:",
            1,
        )[0]

        tree_entries = [
            line
            for line in tree_section.splitlines()
            if line.startswith("- ")
        ]

        self.assertEqual(len(tree_entries), 2000)
        self.assertIn(
            "часть структуры репозитория не передана",
            tree_section,
        )
        self.assertLessEqual(len(tree_section), 60000)

    def test_unknown_files_are_filtered(self):
        """Проверяет, что неизвестные репозиторию файлы исключаются."""

        fake_response = """
        {
            "task_summary": "Добавить авторизацию.",
            "repository_summary": "Python-проект.",
            "relevant_files": [
                {
                    "path": "auth.py",
                    "reason": "Файл содержит авторизацию."
                },
                {
                    "path": "secret.py",
                    "reason": "Несуществующий файл."
                }
            ],
            "implementation_plan": [],
            "acceptance_criteria": [],
            "risks": []
        }
        """

        fake_client = FakeLLMClient(fake_response)
        agent = AnalystAgent(llm_client=fake_client)

        result = agent.analyze(
            "Добавить авторизацию.",
            self.repository,
        )

        self.assertEqual(len(result["relevant_files"]), 1)
        self.assertEqual(
            result["relevant_files"][0]["path"],
            "auth.py",
        )

    def test_analysis_does_not_modify_repository(self):
        """Проверяет, что анализ не изменяет исходные файлы репозитория."""

        original_files = {
            file.path: file.content
            for file in self.repository.files
        }

        fake_response = """
        {
            "task_summary": "Добавить авторизацию.",
            "repository_summary": "Python-проект.",
            "relevant_files": [
                {
                    "path": "auth.py",
                    "reason": "Файл содержит логику авторизации."
                }
            ],
            "implementation_plan": [
                "Изучить текущую реализацию.",
                "Добавить необходимые изменения."
            ],
            "acceptance_criteria": [
                "Авторизация работает корректно."
            ],
            "risks": []
        }
        """

        fake_client = FakeLLMClient(fake_response)
        agent = AnalystAgent(llm_client=fake_client)

        agent.analyze(
            "Добавить авторизацию.",
            self.repository,
        )

        current_files = {
            file.path: file.content
            for file in self.repository.files
        }

        self.assertEqual(original_files, current_files)

    def test_invalid_response(self):
        """Проверяет обработку некорректного ответа языковой модели."""

        fake_client = FakeLLMClient("Это не JSON")
        agent = AnalystAgent(llm_client=fake_client)

        with self.assertRaises(ValueError):
            agent.analyze(
                "Добавить авторизацию.",
                self.repository,
            )

    def test_json_inside_code_block(self):
        """Проверяет обработку JSON, обёрнутого в Markdown-блок."""

        fake_response = """
        ```json
        {
            "task_summary": "Добавить авторизацию.",
            "repository_summary": "Python-проект.",
            "relevant_files": [],
            "implementation_plan": [],
            "acceptance_criteria": [],
            "risks": []
        }
        ```
        """

        fake_client = FakeLLMClient(fake_response)
        agent = AnalystAgent(llm_client=fake_client)

        result = agent.analyze(
            "Добавить авторизацию.",
            self.repository,
        )

        self.assertEqual(
            result["task_summary"],
            "Добавить авторизацию.",
        )

    def test_timeout_error(self):
        """Проверяет передачу ошибки таймаута от языковой модели."""

        class TimeoutLLMClient:
            def complete(self, messages: list[dict[str, str]]) -> str:
                raise TimeoutError(
                    "Превышено время ожидания ответа."
                )

        agent = AnalystAgent(llm_client=TimeoutLLMClient())

        with self.assertRaises(TimeoutError):
            agent.analyze(
                "Добавить авторизацию.",
                self.repository,
            )

    def test_provider_error(self):
        """Проверяет передачу ошибки провайдера языковой модели."""

        class ProviderErrorLLMClient:
            def complete(self, messages: list[dict[str, str]]) -> str:
                raise RuntimeError(
                    "Ошибка подключения к провайдеру."
                )

        agent = AnalystAgent(llm_client=ProviderErrorLLMClient())

        with self.assertRaisesRegex(
            RuntimeError,
            "Ошибка подключения к провайдеру",
        ):
            agent.analyze(
                "Добавить авторизацию.",
                self.repository,
            )

    def test_task_type_analysis(self):
        """Проверяет отражение типа задачи в её описании."""

        fake_response = """
        {
            "task_summary": "Исправление ошибки авторизации: пользователь не может войти в систему.",
            "repository_summary": "Python-проект.",
            "relevant_files": [],
            "implementation_plan": [
                "Изучить текущую логику авторизации.",
                "Найти и исправить причину ошибки."
            ],
            "acceptance_criteria": [
                "Пользователь может войти с корректными данными."
            ],
            "risks": []
        }
        """

        fake_client = FakeLLMClient(fake_response)
        agent = AnalystAgent(llm_client=fake_client)

        result = agent.analyze(
            "Исправить ошибку авторизации.",
            self.repository,
        )

        self.assertIn("Исправление ошибки", result["task_summary"])

    def test_task_constraints_analysis(self):
        """Проверяет отражение ограничений пользователя в результате."""

        fake_response = """
        {
            "task_summary": "Добавить авторизацию без сторонних библиотек.",
            "repository_summary": "Python-проект.",
            "relevant_files": [],
            "implementation_plan": [
                "Реализовать авторизацию средствами Python."
            ],
            "acceptance_criteria": [
                "Авторизация работает без сторонних библиотек."
            ],
            "risks": []
        }
        """

        fake_client = FakeLLMClient(fake_response)
        agent = AnalystAgent(llm_client=fake_client)

        result = agent.analyze(
            "Добавить авторизацию без сторонних библиотек.",
            self.repository,
        )

        result_text = " ".join(
            [
                result["task_summary"],
                *result["acceptance_criteria"],
            ]
        )

        self.assertIn("без сторонних библиотек", result_text)

    def test_task_ambiguity_analysis(self):
        """Проверяет отражение неоднозначностей задачи."""

        fake_response = """
        {
            "task_summary": "Добавить уведомления пользователям.",
            "repository_summary": "Python-проект.",
            "relevant_files": [],
            "implementation_plan": [
                "Уточнить способ отправки уведомлений.",
                "После уточнения реализовать уведомления."
            ],
            "acceptance_criteria": [],
            "risks": [
                "Не указан способ отправки уведомлений: электронная почта, SMS или уведомления внутри приложения."
            ]
        }
        """

        fake_client = FakeLLMClient(fake_response)
        agent = AnalystAgent(llm_client=fake_client)

        result = agent.analyze(
            "Добавить уведомления пользователям.",
            self.repository,
        )

        self.assertTrue(result["risks"])
        self.assertIn("Не указан способ", result["risks"][0])


if __name__ == "__main__":
    unittest.main()
