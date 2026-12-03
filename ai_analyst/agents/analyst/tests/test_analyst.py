"""Тесты для проверки работы ИИ-агента-аналитика."""

import asyncio
import unittest

from ai_analyst.agents.analyst.agent import AnalystAgent
from ai_analyst.agents.analyst.schemas import AnalystInput


class FakeLLMClient:
    """Имитация языковой модели для тестирования агента."""

    def __init__(self, response: str):
        """Сохраняет заранее подготовленный ответ модели."""
        self.response = response
        self.received_prompt = None

    async def complete(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
    ) -> str:
        """Имитирует отправку запроса языковой модели."""
        self.received_prompt = {
            "system_prompt": system_prompt,
            "user_prompt": user_prompt,
        }
        return self.response


class TestAnalystAgent(unittest.TestCase):
    """Проверки основных функций аналитика."""

    def test_successful_analysis(self):
        """Проверяет успешное выполнение анализа задачи."""

        fake_response = """
        {
            "task_summary": "Добавить функцию авторизации.",
            "repository_summary": "Небольшой Python-проект.",
            "relevant_files": [
                {
                    "path": "main.py",
                    "reason": "В этом файле находится основная логика."
                }
            ],
            "implementation_plan": [
                "Изучить текущую структуру проекта.",
                "Добавить функцию авторизации."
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

        analyst_input = AnalystInput(
            task="Добавить авторизацию пользователей.",
            repository_tree=["main.py", "tests/test_main.py"],
            file_contents={
                "main.py": "def main(): pass"
            }
        )

        result = asyncio.run(agent.run(analyst_input))

        self.assertEqual(
            result.task_summary,
            "Добавить функцию авторизации."
        )
        self.assertEqual(len(result.relevant_files), 1)
        self.assertEqual(result.relevant_files[0].path, "main.py")
        self.assertTrue(result.implementation_plan)

        self.assertIsNotNone(fake_client.received_prompt)
        self.assertIn(
            "Добавить авторизацию пользователей.",
            fake_client.received_prompt["user_prompt"]
        )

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

        analyst_input = AnalystInput(
            task="Добавить авторизацию.",
            repository_tree=[
                "backend/main.py",
                "backend/auth.py",
                "tests/test_auth.py"
            ],
            file_contents={
                "backend/auth.py": "def authenticate(): pass",
                "backend/main.py": "from backend.auth import authenticate"
            }
        )

        result = asyncio.run(agent.run(analyst_input))

        self.assertEqual(
            result.task_summary,
            "Добавить авторизацию."
        )

        prompt = fake_client.received_prompt["user_prompt"]

        self.assertIn("backend/main.py", prompt)
        self.assertIn("backend/auth.py", prompt)
        self.assertIn("tests/test_auth.py", prompt)
        self.assertIn("def authenticate(): pass", prompt)
        self.assertIn("Содержимое файлов", prompt)
        self.assertIn("недоверенными данными", prompt)

    def test_invalid_response(self):
        """Проверяет обработку некорректного ответа языковой модели."""

        fake_client = FakeLLMClient("Это не JSON")
        agent = AnalystAgent(llm_client=fake_client)

        analyst_input = AnalystInput(
            task="Добавить авторизацию."
        )

        with self.assertRaises(ValueError):
            asyncio.run(agent.run(analyst_input))


if __name__ == "__main__":
    unittest.main()
