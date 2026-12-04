export const agents = [
  { id: 'analyst', name: 'Analyst', detail: 'План работы и критерии приёмки' },
  { id: 'developer', name: 'Developer', detail: 'Изменения в коде и тестах' },
  { id: 'reviewer', name: 'Reviewer', detail: 'Проверка кода и замечания' },
]

export const allAgents = agents.map(agent => agent.id)
export const stageLabels = {
  created: 'Задача в очереди',
  fetching_repository: 'Загрузка файлов репозитория',
  analyzing: 'Анализ репозитория',
  developing: 'Подготовка изменений',
  reviewing: 'Проверка кода',
  revision: 'Исправление замечаний',
  completed: 'Задача завершена',
  completed_with_warnings: 'Завершено с замечаниями',
  failed: 'Выполнение прервано',
}

export function isTerminal(status) {
  return ['completed', 'completed_with_warnings', 'failed'].includes(status)
}

export function agentState(id, selected, snapshot, result) {
  if (!selected.includes(id)) return 'Не выбран'
  const { status, error } = snapshot ?? {}
  if (status === 'failed') {
    if (error?.details?.stage === id) return 'Ошибка'
    if (result?.agent_runs?.some(run => run.agent === id)) return 'Готово'
    return 'Остановлен'
  }
  if (isTerminal(status)) {
    return id === 'reviewer' && status === 'completed_with_warnings' ? 'Есть замечания' : 'Готово'
  }
  if (status === 'revision' && id === 'reviewer') return 'Запросил правки'
  const current = { analyzing: 'analyst', developing: 'developer', reviewing: 'reviewer', revision: 'developer' }[status]
  if (id === current) return 'В работе'
  return allAgents.indexOf(id) < allAgents.indexOf(current) ? 'Готово' : 'Ожидает'
}
