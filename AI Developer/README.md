# AI Developer

Роль участника 3 в Agent Team MVP: генерация изменений кода по задаче и анализу, формирование unified diff и исправления по замечаниям Reviewer.

## Контракт

`DeveloperAgent.run(task, analysis, files, review=None) -> DevelopmentResult`. Входные файлы — отображение относительного POSIX-пути в текст. Ответ модели — JSON: `{"summary":"...","changes":[{"path":"...","content":"..."}],"notes":["..."]}`.

Агент не выполняет команды, не запускает код и не отправляет изменения на GitHub. Результат записывается только в указанную рабочую копию после отдельного вызова `write_changes`.

## LLM

OpenAI-compatible Chat Completions API через стандартную библиотеку Python. Настройки: `LLM_BASE_URL`, `LLM_API_KEY`, `LLM_MODEL`. Для интеграции можно передать `complete(messages) -> str`.

## Проверка

Из `AI Developer/`: `python -m unittest discover -s tests -v`.
